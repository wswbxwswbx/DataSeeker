import base64
import os


def process_image(image_path):
    if not image_path:
        return ""
    if os.path.exists(image_path):
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode("utf-8")
    return base64.b64encode(image_path.encode("utf-8")).decode("utf-8")

