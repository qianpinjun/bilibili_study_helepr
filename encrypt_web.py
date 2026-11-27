#!/usr/bin/env python3
r"""
Encrypt web_src/{app.css, app.html, app.js} into a hardened, self-contained docs/index.html
using PBKDF2-HMAC-SHA256 (200,000 iterations) + AES-256-GCM.

Why:
- Before unlocking, #appRoot is completely empty and the app HTML/CSS/JS do NOT exist in the DOM.
- Deleting the QR/login overlay in browser DevTools leaves only a blank page.
- Forging localStorage fails AES-GCM authentication tag verification.
- The plaintext access code is NEVER stored in docs/index.html or git history.

Usage:
    $env:BILI_ACCESS_CODE = "your-code"
    .\.venv\Scripts\python.exe encrypt_web.py
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import json
import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


ITERATIONS = 200_000
SALT_PREFIX = "bili-study-v1:"


SHELL_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Bilibili Study Video Helper · B站学习视频助手</title>
  <style id="baseStyle">
    :root {
      --pink: #FB7299;
      --pink-hover: #E85B84;
      --pink-soft: #FFF0F5;
      --pink-border: #FFD0DF;
      --blue: #00AEEC;
      --blue-hover: #0095CC;
      --blue-soft: #EBF8FF;
      --green: #16A34A;
      --amber: #D97706;
      --red: #EF4444;
      --red-hover: #DC2626;
      --bg: #F6F7F8;
      --surface: #FFFFFF;
      --surface-alt: #F9FAFB;
      --border: #E3E5E7;
      --text: #18191C;
      --text-secondary: #61666D;
      --text-muted: #9499A0;
      --btn-subtle: #F1F2F3;
      --btn-subtle-hover: #E3E5E7;
      --shadow: 0 2px 12px rgba(24, 25, 28, 0.05);
      --shadow-lg: 0 18px 44px rgba(24, 25, 28, 0.16);
      --radius: 14px;
    }
    [data-theme="dark"] {
      --pink-soft: #2D1E25;
      --pink-border: #5C2B3D;
      --blue-soft: #152834;
      --bg: #141517;
      --surface: #1F2023;
      --surface-alt: #26282C;
      --border: #2F3136;
      --text: #F1F2F3;
      --text-secondary: #A8ADB5;
      --text-muted: #767C85;
      --btn-subtle: #2A2C31;
      --btn-subtle-hover: #35383F;
      --shadow: 0 2px 12px rgba(0, 0, 0, 0.25);
      --shadow-lg: 0 18px 44px rgba(0, 0, 0, 0.55);
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      min-height: 100vh;
      transition: background 0.2s, color 0.2s;
    }
    @keyframes fadeSlide {
      from { opacity: 0; transform: translateY(-4px); }
      to { opacity: 1; transform: translateY(0); }
    }
    .seg-group {
      display: inline-flex;
      background: var(--btn-subtle);
      border-radius: 9px;
      padding: 3px;
      gap: 2px;
    }
    .seg-btn {
      border: none;
      background: transparent;
      color: var(--text-secondary);
      font-size: 12px;
      font-weight: 600;
      padding: 5px 11px;
      border-radius: 7px;
      cursor: pointer;
      transition: all 0.15s;
    }
    .seg-btn:hover { color: var(--text); }
    .seg-btn.active {
      background: var(--pink);
      color: #fff;
      box-shadow: 0 1px 4px rgba(251, 114, 153, 0.35);
    }
    .icon-btn {
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      height: 32px;
      min-width: 34px;
      padding: 0 10px;
      border-radius: 9px;
      cursor: pointer;
      font-size: 14px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .icon-btn:hover { background: var(--btn-subtle); }
    .btn {
      border: none;
      border-radius: 9px;
      font-size: 13px;
      font-weight: 600;
      padding: 8px 14px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: all 0.15s;
      text-decoration: none;
      font-family: inherit;
    }
    .btn:disabled { opacity: 0.48; cursor: not-allowed; }
    .btn-sm { padding: 6px 11px; font-size: 12px; border-radius: 8px; }
    .btn-pink { background: var(--pink); color: #fff; }
    .btn-pink:hover:not(:disabled) { background: var(--pink-hover); }
    .btn-blue { background: var(--blue); color: #fff; }
    .btn-blue:hover:not(:disabled) { background: var(--blue-hover); }
    .btn-blue-soft { background: var(--blue-soft); color: var(--blue); }
    .btn-blue-soft:hover:not(:disabled) { filter: brightness(0.95); }
    .btn-subtle { background: var(--btn-subtle); color: var(--text); }
    .btn-subtle:hover:not(:disabled) { background: var(--btn-subtle-hover); }
    .btn-danger { background: var(--red); color: #fff; }
    .btn-danger:hover:not(:disabled) { background: var(--red-hover); }
    .btn-wechat { background: #07C160; color: #fff; }
    .btn-wechat:hover:not(:disabled) { background: #06AD56; }
    .text-input {
      flex: 1;
      height: 36px;
      border: 1.5px solid var(--border);
      background: var(--surface-alt);
      color: var(--text);
      border-radius: 9px;
      padding: 0 11px;
      font-size: 13px;
      font-family: inherit;
      outline: none;
    }
    .text-input:focus { border-color: var(--pink); background: var(--surface); }

    /* Encrypted Gate */
    .gate-wrap {
      min-height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
      background: radial-gradient(circle at top right, rgba(251,114,153,0.12), transparent 45%),
                  radial-gradient(circle at bottom left, rgba(0,174,236,0.12), transparent 45%),
                  var(--bg);
    }
    .gate-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 24px 26px;
      width: 100%;
      max-width: 650px;
      box-shadow: var(--shadow-lg);
      animation: fadeSlide 0.2s ease;
    }
    .gate-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 18px;
      flex-wrap: wrap;
    }
    .gate-brand { display: flex; align-items: center; gap: 10px; }
    .gate-grid {
      display: grid;
      grid-template-columns: 235px 1fr;
      gap: 22px;
      align-items: center;
    }
    .pay-panel {
      background: linear-gradient(180deg, #07C160 0%, #06AD56 100%);
      border-radius: 16px;
      padding: 14px;
      text-align: center;
      color: #fff;
      box-shadow: 0 8px 22px rgba(7, 193, 96, 0.25);
    }
    .pay-price { font-size: 20px; font-weight: 800; margin-bottom: 8px; }
    .pay-qr-wrap { background: #fff; border-radius: 12px; padding: 6px; overflow: hidden; }
    .pay-qr-wrap img { width: 100%; height: auto; display: block; border-radius: 8px; }
    .pay-caption { margin-top: 8px; font-size: 11.5px; opacity: 0.95; }
    .code-panel { display: flex; flex-direction: column; gap: 10px; }
    .code-panel h3 { font-size: 17px; font-weight: 800; }
    .code-panel p { font-size: 13px; color: var(--text-secondary); line-height: 1.55; }
    .sec-pill {
      display: inline-flex; align-items: center; gap: 5px; align-self: flex-start;
      background: var(--blue-soft); color: var(--blue);
      font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 99px;
    }
    .code-input-wrap { display: flex; gap: 6px; margin-top: 4px; }
    .code-error { font-size: 12px; font-weight: 600; color: var(--red); min-height: 18px; }

    .toast {
      position: fixed; bottom: 22px; right: 22px;
      background: var(--text); color: var(--surface);
      padding: 10px 16px; border-radius: 10px;
      font-size: 13px; font-weight: 600;
      box-shadow: var(--shadow-lg);
      opacity: 0; transform: translateY(10px);
      pointer-events: none; transition: all 0.2s; z-index: 200;
    }
    .toast.show { opacity: 1; transform: translateY(0); }

    @media (max-width: 640px) {
      .gate-grid { grid-template-columns: 1fr; }
      .pay-panel { max-width: 240px; margin: 0 auto; }
    }
  </style>
</head>
<body>
  <!-- Empty until AES-256-GCM decryption succeeds -->
  <div id="appRoot"></div>

  <!-- Hardened Gate (deleting this element only leaves an empty page) -->
  <div class="gate-wrap" id="accessGate">
    <div class="gate-card">
      <div class="gate-top">
        <div class="gate-brand">
          <svg viewBox="0 0 512 512" style="width:34px;height:34px;" aria-hidden="true">
            <line x1="168" y1="54" x2="222" y2="126" stroke="#FB7299" stroke-width="28" stroke-linecap="round"/>
            <line x1="344" y1="54" x2="290" y2="126" stroke="#FB7299" stroke-width="28" stroke-linecap="round"/>
            <circle cx="168" cy="54" r="16" fill="#FB7299"/>
            <circle cx="344" cy="54" r="16" fill="#FB7299"/>
            <rect x="42" y="110" width="428" height="324" rx="84" fill="#FB7299"/>
            <rect x="84" y="152" width="344" height="240" rx="50" fill="#FFFFFF"/>
            <rect x="232" y="182" width="48" height="104" rx="18" fill="#00AEEC"/>
            <polygon points="176,260 336,260 256,344" fill="#00AEEC"/>
            <rect x="166" y="352" width="180" height="22" rx="11" fill="#FB7299"/>
          </svg>
          <strong style="font-size:15.5px;" data-g="title">Bilibili Study Video Helper</strong>
        </div>
        <div class="seg-group" id="gateLangGroup">
          <button class="seg-btn active" data-lang="EN">EN</button>
          <button class="seg-btn" data-lang="中文">中文</button>
          <button class="seg-btn" data-lang="FR">FR</button>
        </div>
      </div>

      <div class="gate-grid">
        <div class="pay-panel">
          <div class="pay-price" data-g="price">¥5 · WeChat Pay</div>
          <div class="pay-qr-wrap">
            <img src="./wechat_pay.jpg" alt="WeChat Pay QR Code (¥5)" />
          </div>
          <div class="pay-caption" data-g="caption">Scan with WeChat to pay ¥5</div>
        </div>

        <div class="code-panel">
          <span class="sec-pill">🔒 AES-256-GCM Encrypted</span>
          <h3 data-g="heading">Unlock Access</h3>
          <p data-g="desc">
            Pay ¥5 via WeChat Pay on the left to obtain an access code, or enter your access code below to decrypt and load the app:
          </p>
          <div class="code-input-wrap">
            <input class="text-input" type="password" id="accessCodeInput" placeholder="Enter access code..." autocomplete="off" />
            <button class="icon-btn" id="toggleCodeVisBtn" title="Show/Hide" style="height:36px;">👁</button>
          </div>
          <div class="code-error" id="accessCodeError"></div>
          <button class="btn btn-pink" id="unlockBtn" style="height:40px;font-size:14px;" data-g="unlock">Decrypt &amp; Enter</button>
        </div>
      </div>
    </div>
  </div>

  <div class="toast" id="toast"></div>

  <script>
    (() => {
      const ENCRYPTED_BUNDLE = __ENCRYPTED_BUNDLE__;
      const KEY_STORAGE = "bili_study_aes_k1";
      let gateLang = "EN";
      let cooldownUntil = 0;

      const GATE_I18N = {
        EN: {
          title: "Bilibili Study Video Helper",
          price: "¥5 · WeChat Pay",
          caption: "Scan with WeChat to pay ¥5",
          heading: "Unlock Access",
          desc: "Pay ¥5 via WeChat Pay on the left to support the author and receive an access code, or enter your access code below to decrypt and open the app:",
          placeholder: "Enter access code...",
          unlock: "Decrypt & Enter",
          unlocking: "Decrypting...",
          wrong: "Invalid access code. Decryption failed.",
          wait: "Too many attempts — wait a moment...",
          no_crypto: "Open via HTTPS (GitHub Pages) or http://127.0.0.1:8765 to use AES-256 decryption.",
          welcome: "Decrypted & unlocked! Welcome.",
        },
        "中文": {
          title: "B站学习视频助手",
          price: "¥5 · 微信扫码支付",
          caption: "使用微信扫描二维码支付 5 元",
          heading: "加密验证解锁",
          desc: "请扫描左侧微信收款码支付 5 元支持作者获取激活码，或输入专属激活码解密并进入软件（未解密前页面不含任何功能代码）：",
          placeholder: "请输入专属激活码...",
          unlock: "解密并进入",
          unlocking: "正在验证解密...",
          wrong: "激活码错误，无法解密。",
          wait: "尝试过于频繁，请稍等片刻...",
          no_crypto: "请通过 HTTPS（GitHub Pages）或 http://127.0.0.1:8765 打开以启用 AES-256 解密。",
          welcome: "解密成功，欢迎使用！",
        },
        FR: {
          title: "Assistant Vidéo Bilibili",
          price: "¥5 · WeChat Pay",
          caption: "Scannez avec WeChat pour payer 5 ¥",
          heading: "Débloquer l'accès",
          desc: "Payez 5 ¥ via WeChat Pay à gauche pour obtenir un code d'accès, ou saisissez votre code ci-dessous pour déchiffrer et ouvrir l'application :",
          placeholder: "Entrez le code d'accès...",
          unlock: "Déchiffrer et entrer",
          unlocking: "Déchiffrement...",
          wrong: "Code d'accès incorrect. Échec du déchiffrement.",
          wait: "Trop de tentatives — patientez...",
          no_crypto: "Ouvrez via HTTPS (GitHub Pages) ou http://127.0.0.1:8765 pour le déchiffrement AES-256.",
          welcome: "Accès déchiffré ! Bienvenue.",
        }
      };

      const $ = (id) => document.getElementById(id);
      const gt = (k) => (GATE_I18N[gateLang] && GATE_I18N[gateLang][k]) || GATE_I18N.EN[k] || k;

      function showToast(msg) {
        const el = $("toast");
        el.textContent = msg;
        el.classList.add("show");
        clearTimeout(el._timer);
        el._timer = setTimeout(() => el.classList.remove("show"), 2800);
      }

      function applyGateLang() {
        document.querySelectorAll("[data-g]").forEach((el) => { el.textContent = gt(el.dataset.g); });
        $("accessCodeInput").placeholder = gt("placeholder");
        document.querySelectorAll("#gateLangGroup .seg-btn").forEach((b) => {
          b.classList.toggle("active", b.dataset.lang === gateLang);
        });
      }

      function b64ToBytes(b64) {
        const bin = atob(b64);
        const out = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
        return out;
      }

      function bytesToB64(bytes) {
        let bin = "";
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        return btoa(bin);
      }

      async function deriveAesKey(passphrase) {
        const baseKey = await crypto.subtle.importKey(
          "raw",
          new TextEncoder().encode(passphrase),
          "PBKDF2",
          false,
          ["deriveKey"]
        );
        return crypto.subtle.deriveKey(
          {
            name: "PBKDF2",
            salt: b64ToBytes(ENCRYPTED_BUNDLE.salt),
            iterations: ENCRYPTED_BUNDLE.iter,
            hash: "SHA-256",
          },
          baseKey,
          { name: "AES-GCM", length: 256 },
          true,
          ["decrypt"]
        );
      }

      async function decryptWithKey(aesKey) {
        const plainBuf = await crypto.subtle.decrypt(
          { name: "AES-GCM", iv: b64ToBytes(ENCRYPTED_BUNDLE.iv) },
          aesKey,
          b64ToBytes(ENCRYPTED_BUNDLE.ct)
        );
        return JSON.parse(new TextDecoder().decode(plainBuf));
      }

      function lockApp() {
        try { localStorage.removeItem(KEY_STORAGE); } catch {}
        const dynStyle = $("appDynamicStyle");
        if (dynStyle) dynStyle.remove();
        $("appRoot").innerHTML = "";
        location.reload();
      }

      function mountDecryptedApp(payload) {
        const gate = $("accessGate");
        if (gate) gate.remove();

        const styleEl = document.createElement("style");
        styleEl.id = "appDynamicStyle";
        styleEl.textContent = payload.css;
        document.head.appendChild(styleEl);

        $("appRoot").innerHTML = payload.html;
        const boot = new Function("API_TOKEN", "INITIAL_LANG", "LOCK_APP", "SHOW_TOAST", payload.js);
        boot(payload.apiToken, gateLang, lockApp, showToast);
      }

      async function tryStoredKey() {
        if (!window.crypto || !window.crypto.subtle) return false;
        let saved = null;
        try { saved = localStorage.getItem(KEY_STORAGE); } catch {}
        if (!saved) return false;
        try {
          const raw = b64ToBytes(saved);
          const aesKey = await crypto.subtle.importKey("raw", raw, { name: "AES-GCM" }, false, ["decrypt"]);
          const payload = await decryptWithKey(aesKey);
          mountDecryptedApp(payload);
          return true;
        } catch {
          try { localStorage.removeItem(KEY_STORAGE); } catch {}
          return false;
        }
      }

      async function attemptUnlock() {
        if (!window.crypto || !window.crypto.subtle) {
          $("accessCodeError").textContent = gt("no_crypto");
          return;
        }
        if (Date.now() < cooldownUntil) {
          $("accessCodeError").textContent = gt("wait");
          return;
        }
        const code = $("accessCodeInput").value.trim();
        if (!code) {
          $("accessCodeError").textContent = gt("wrong");
          return;
        }

        const btn = $("unlockBtn");
        btn.disabled = true;
        btn.textContent = gt("unlocking");
        $("accessCodeError").textContent = "";

        try {
          const aesKey = await deriveAesKey(code);
          const payload = await decryptWithKey(aesKey);
          const rawKey = new Uint8Array(await crypto.subtle.exportKey("raw", aesKey));
          try { localStorage.setItem(KEY_STORAGE, bytesToB64(rawKey)); } catch {}
          mountDecryptedApp(payload);
          showToast(gt("welcome"));
        } catch {
          cooldownUntil = Date.now() + 1500;
          $("accessCodeError").textContent = gt("wrong");
          btn.disabled = false;
          btn.textContent = gt("unlock");
        }
      }

      document.querySelectorAll("#gateLangGroup .seg-btn").forEach((b) => {
        b.addEventListener("click", () => {
          gateLang = b.dataset.lang;
          applyGateLang();
        });
      });

      $("unlockBtn").addEventListener("click", attemptUnlock);
      $("accessCodeInput").addEventListener("keydown", (e) => {
        if (e.key === "Enter") attemptUnlock();
      });
      $("toggleCodeVisBtn").addEventListener("click", () => {
        const inp = $("accessCodeInput");
        inp.type = inp.type === "password" ? "text" : "password";
      });

      applyGateLang();
      tryStoredKey();
    })();
  </script>
</body>
</html>
"""


def main() -> int:
    root = Path(__file__).resolve().parent
    src_dir = root / "web_src"
    out_file = root / "docs" / "index.html"

    css = (src_dir / "app.css").read_text(encoding="utf-8")
    html = (src_dir / "app.html").read_text(encoding="utf-8")
    js = (src_dir / "app.js").read_text(encoding="utf-8")

    code = os.environ.get("BILI_ACCESS_CODE")
    if not code and len(sys.argv) > 1:
        code = sys.argv[1]
    if not code:
        code = getpass.getpass("Enter access code to encrypt web bundle: ").strip()
    if not code:
        print("Error: Access code cannot be empty.", file=sys.stderr)
        return 1

    api_token = hashlib.sha256((SALT_PREFIX + code).encode("utf-8")).hexdigest()
    server_token_hash = hashlib.sha256(("api:" + api_token).encode("utf-8")).hexdigest()

    payload_bytes = json.dumps(
        {"css": css, "html": html, "js": js, "apiToken": api_token},
        ensure_ascii=False,
    ).encode("utf-8")

    salt = os.urandom(16)
    iv = os.urandom(12)
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITERATIONS)
    key = kdf.derive(code.encode("utf-8"))
    ciphertext = AESGCM(key).encrypt(iv, payload_bytes, None)

    bundle = {
        "iter": ITERATIONS,
        "salt": base64.b64encode(salt).decode("ascii"),
        "iv": base64.b64encode(iv).decode("ascii"),
        "ct": base64.b64encode(ciphertext).decode("ascii"),
    }

    output_html = SHELL_TEMPLATE.replace("__ENCRYPTED_BUNDLE__", json.dumps(bundle))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(output_html, encoding="utf-8")

    print(f"Encrypted bundle written to: {out_file} ({len(output_html)} bytes)")
    print(f"Server API token hash (for bili_web.py): {server_token_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
