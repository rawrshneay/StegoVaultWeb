from flask import Flask, render_template, request, send_file
from werkzeug.utils import secure_filename
from cryptography.fernet import Fernet
from PIL import Image
import io, os, base64, hashlib

app = Flask(__name__)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


# 🔑 Generate a Fernet key from master password (deterministic)
def get_key(master_key: str) -> bytes:
    # Derive 32-byte key using SHA256 hash of master password
    hashed = hashlib.sha256(master_key.encode()).digest()
    return base64.urlsafe_b64encode(hashed)


# 🔑 Embed text into an image (simple LSB method)
def embed_text_in_image(image_path, text, output_path):
    img = Image.open(image_path).convert("RGB")
    encoded = img.copy()
    width, height = img.size
    index = 0

    binary = ''.join([format(ord(i), "08b") for i in text]) + "1111111111111110"  # EOF marker

    for row in range(height):
        for col in range(width):
            if index < len(binary):
                r, g, b = img.getpixel((col, row))
                r = (r & ~1) | int(binary[index])
                encoded.putpixel((col, row), (r, g, b))
                index += 1
            else:
                encoded.save(output_path)
                return


# 🔑 Extract text from image
def extract_text_from_image(image_path):
    img = Image.open(image_path).convert("RGB")
    binary = ""
    for row in range(img.size[1]):
        for col in range(img.size[0]):
            r, g, b = img.getpixel((col, row))
            binary += str(r & 1)

    chars = [binary[i:i+8] for i in range(0, len(binary), 8)]
    decoded = ""
    for c in chars:
        if c == "11111110":  # EOF marker
            break
        decoded += chr(int(c, 2))
    return decoded


@app.route("/", methods=["GET", "POST"])
def index():
    message = None
    if request.method == "POST":
        if "store" in request.form:
            service = request.form["service"]
            username = request.form["username"]
            password = request.form["password"]
            master_key = request.form["master"]

            file = request.files["cover"]
            filename = secure_filename(file.filename)
            cover_path = os.path.join(UPLOAD_FOLDER, filename)
            file.save(cover_path)

            # Encrypt credentials
            cipher = Fernet(get_key(master_key))
            creds = f"{service}:{username}:{password}"
            encrypted = cipher.encrypt(creds.encode())

            stego_path = os.path.join(UPLOAD_FOLDER, "stego_" + filename)
            embed_text_in_image(cover_path, encrypted.decode(), stego_path)

            return send_file(stego_path, as_attachment=True)

        elif "retrieve" in request.form:
            master_key = request.form["master"]
            file = request.files["stego"]
            filename = secure_filename(file.filename)
            stego_path = os.path.join(UPLOAD_FOLDER, filename)
            file.save(stego_path)

            extracted = extract_text_from_image(stego_path)
            try:
                cipher = Fernet(get_key(master_key))
                decrypted = cipher.decrypt(extracted.encode()).decode()
                message = f"Retrieved: {decrypted}"
            except Exception as e:
                message = f"❌ Failed to decrypt credentials (wrong key or image)."

    return render_template("index.html", message=message)


if __name__ == "__main__":
    app.run(debug=True)
