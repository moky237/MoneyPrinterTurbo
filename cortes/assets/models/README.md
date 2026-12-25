# Modelos de visão (CPU, OpenCV)

| Arquivo | Uso | Licença | Tamanho | No git |
|---|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | detectar rostos (YuNet) | MIT (`YUNET_LICENSE`) | 230 KB | sim |
| `face_recognition_sface_2021dec.onnx` | identidade do rosto (SFace), só para separar elenco de gente de fora no mesmo vídeo | Apache-2.0 (`SFACE_LICENSE`) | 38,7 MB | não |

SFace (OpenCV Zoo), baixado em 2026-12-24:

```bash
curl -L -o assets/models/face_recognition_sface_2021dec.onnx \
  https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx
sha256sum assets/models/face_recognition_sface_2021dec.onnx
# 0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79
```

Sem o SFace, a checagem de terceiros com rosto fica "indisponível" (registrado na análise e no QA); as checagens
de "sem ninguém em cena" e de barras pretas seguem funcionando.
