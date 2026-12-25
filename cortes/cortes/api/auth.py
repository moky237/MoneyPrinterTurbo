"""Autenticação do painel (SEC): usuário e senha, sessão em cookie HttpOnly, token CSRF por sessão.

- Senha: PBKDF2-SHA256 (stdlib), 390 mil iterações, sal aleatório; comparação em tempo constante.
- Sessão: token aleatório de 256 bits só no cookie; o banco guarda o SHA-256 dele (vazar o banco não dá acesso).
- CSRF: além do Content-Type JSON + Origin (app.py), toda escrita exige o cabeçalho X-CSRF-Token da sessão.
- Primeiro acesso: sem nenhum usuário, o painel pede a criação do administrador — só do loopback E com o código de
  uso único gravado em data/setup-token.txt ao subir o painel (um proxy local faria todo cliente parecer 127.0.0.1).
- Força bruta: 5 falhas por usuário/IP em 5 min bloqueiam aquele IP; 20 falhas do usuário em 15 min (qualquer IP)
  bloqueiam o usuário. Checar, verificar e registrar a falha é atômico (pedidos em paralelo não ganham tentativas).
- Usuário inexistente custa o mesmo que o existente (hash fictício com as mesmas iterações).
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import utcnow
from ..models import PanelSession, User

COOKIE = "cortes_session"
SESSION_TTL = timedelta(hours=12)
ITERATIONS = 390_000
ROLES = {"admin": 3, "reviewer": 2, "viewer": 1}
MAX_FAILS, LOCK_S = 5, 300
MAX_USER_FAILS, USER_LOCK_S = 20, 900

_fails: dict[str, list[float]] = {}
_lock = threading.Lock()
_login_lock = threading.Lock()     # serializa as tentativas de login (o PBKDF2 já custa ~0,3 s cada)
_DUMMY: str | None = None


def hash_password(pw: str, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        algo, it, salt, digest = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk.hex(), digest)


def password_problem(pw: str) -> str | None:
    if len(pw) < 10:
        return "a senha precisa ter pelo menos 10 caracteres"
    if pw.lower() == pw or pw.upper() == pw or not any(c.isdigit() for c in pw):
        return "use letras maiúsculas, minúsculas e números"
    return None


def has_users(s: Session) -> bool:
    return (s.scalar(select(func.count(User.id))) or 0) > 0


def create_user(s: Session, username: str, password: str, role: str = "admin") -> User:
    username = username.strip().lower()
    if not username or len(username) > 64 or not username.replace(".", "").replace("_", "").isalnum():
        raise ValueError("nome de usuário inválido (letras, números, ponto e _)")
    if role not in ROLES:
        raise ValueError("papel inválido")
    if (p := password_problem(password)) is not None:
        raise ValueError(p)
    if s.scalar(select(User).where(User.username == username)):
        raise ValueError("usuário já existe")
    u = User(username=username, password_hash=hash_password(password), role=role)
    s.add(u)
    s.flush()
    return u


def _key(username: str, ip: str) -> str:
    return f"{username.strip().lower()[:64]}|{ip}"


def _ukey(username: str) -> str:
    return f"{username.strip().lower()[:64]}|*"


def _recent(key: str, window: float) -> list[float]:
    now = time.monotonic()
    ts = [t for t in _fails.get(key, []) if now - t < window]
    if ts:
        _fails[key] = ts
    else:
        _fails.pop(key, None)
    return ts


def locked(username: str, ip: str) -> bool:
    with _lock:
        if len(_fails) > 5000:     # não cresce sem limite (nomes/IPs inventados)
            for k in list(_fails):
                _recent(k, USER_LOCK_S)
        return (len(_recent(_key(username, ip), LOCK_S)) >= MAX_FAILS
                or len(_recent(_ukey(username), USER_LOCK_S)) >= MAX_USER_FAILS)


def _fail(username: str, ip: str) -> None:
    with _lock:
        _fails.setdefault(_key(username, ip), []).append(time.monotonic())
        _fails.setdefault(_ukey(username), []).append(time.monotonic())


def _dummy_hash() -> str:
    global _DUMMY
    if _DUMMY is None:
        _DUMMY = hash_password(secrets.token_hex(16))
    return _DUMMY


def login(s: Session, username: str, password: str, ip: str) -> tuple[str, PanelSession] | None:
    """Devolve (token, sessão) ou None. O token em claro só existe aqui e no cookie."""
    with _login_lock:
        if locked(username, ip):
            return None
        u = s.scalar(select(User).where(User.username == username.strip().lower()))
        # mesmo custo quando o usuário não existe (não revela quais nomes existem)
        ok = verify_password(password, u.password_hash if u else _dummy_hash())
        if not u or not ok or u.disabled:
            _fail(username, ip)
            return None
        with _lock:
            _fails.pop(_key(username, ip), None)
    token = secrets.token_urlsafe(32)
    sess = PanelSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id=u.id,
                        csrf=secrets.token_urlsafe(24), expires_at=utcnow() + SESSION_TTL)
    u.last_login_at = utcnow()
    s.add(sess)
    s.flush()
    return token, sess


def resolve(s: Session, token: str | None) -> tuple[User, PanelSession] | None:
    if not token:
        return None
    sess = s.scalar(select(PanelSession).where(PanelSession.token_hash == hashlib.sha256(token.encode()).hexdigest()))
    if sess is None or sess.expires_at < utcnow():
        return None
    u = s.get(User, sess.user_id)
    if u is None or u.disabled:
        return None
    return u, sess


def logout(s: Session, token: str | None) -> None:
    if token:
        sess = s.scalar(select(PanelSession).where(
            PanelSession.token_hash == hashlib.sha256(token.encode()).hexdigest()))
        if sess:
            s.delete(sess)


def drop_sessions(s: Session, user_id: int) -> int:
    rows = s.scalars(select(PanelSession).where(PanelSession.user_id == user_id)).all()
    for r in rows:
        s.delete(r)
    return len(rows)


def update_user(s: Session, u: User, *, role: str | None = None, disabled: bool | None = None,
                password: str | None = None) -> dict:
    """Trocar papel, desativar ou redefinir a senha derruba todas as sessões do usuário."""
    changed = {}
    if role is not None and role != u.role:
        if role not in ROLES:
            raise ValueError("papel inválido")
        u.role, changed["role"] = role, role
    if disabled is not None and disabled != u.disabled:
        u.disabled, changed["disabled"] = disabled, disabled
    if password:
        if (p := password_problem(password)) is not None:
            raise ValueError(p)
        u.password_hash, changed["password"] = hash_password(password), "redefinida"
    if changed:
        changed["sessions_dropped"] = drop_sessions(s, u.id)
    return changed


# Código de uso único para criar o 1º administrador (ver docstring).
def setup_token_path():
    from ..config import get_settings
    return get_settings().data_dir / "setup-token.txt"


def ensure_setup_token(s: Session) -> str | None:
    """Sem usuários: gera (ou reaproveita) o código e grava no arquivo. Com usuários: apaga o arquivo."""
    path = setup_token_path()
    if has_users(s):
        path.unlink(missing_ok=True)
        return None
    if path.is_file():
        tok = path.read_text(encoding="utf-8").strip()
        if len(tok) >= 16:
            return tok
    tok = secrets.token_urlsafe(12)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(tok, encoding="utf-8")
    return tok


def check_setup_token(given: str) -> bool:
    path = setup_token_path()
    if not path.is_file() or not given:
        return False
    return hmac.compare_digest(path.read_text(encoding="utf-8").strip(), given.strip())


def purge_expired(s: Session) -> int:
    rows = s.scalars(select(PanelSession).where(PanelSession.expires_at < utcnow())).all()
    for r in rows:
        s.delete(r)
    return len(rows)


def allowed(user: User, need: str) -> bool:
    return ROLES.get(user.role, 0) >= ROLES[need]
