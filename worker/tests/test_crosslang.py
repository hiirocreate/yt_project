"""Web(Node)で暗号化したOAuthトークンをワーカー(Python)で復号できること(形式互換)を検証。"""
import base64, os, shutil, subprocess, pathlib, pytest
from factory.crypto import decrypt_json

WEB = pathlib.Path(__file__).resolve().parents[2] / "web"

@pytest.mark.skipif(not shutil.which("node") or not (WEB / "lib/crypto.ts").exists(), reason="node not available")
def test_node_encrypted_token_decrypts_in_python(tmp_path):
    key = base64.b64encode(os.urandom(32)).decode()
    js = tmp_path / "e.mjs"
    js.write_text("""import { createCipheriv, randomBytes } from 'node:crypto';
const k = Buffer.from(process.env.K, 'base64'); const n = randomBytes(12); const c = createCipheriv('aes-256-gcm', k, n);
const ct = Buffer.concat([c.update(JSON.stringify({refresh_token:'from-node'}), 'utf8'), c.final()]);
process.stdout.write(Buffer.concat([n, ct, c.getAuthTag()]).toString('base64'));""")
    out = subprocess.run(["node", str(js)], capture_output=True, text=True, env={**os.environ, "K": key}, check=True).stdout
    assert decrypt_json(out, key) == {"refresh_token": "from-node"}
