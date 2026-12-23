import io
import os
import re
import secrets
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path

import requests
from flask import Flask, after_this_request, jsonify, render_template_string, request, send_file, session

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", secrets.token_hex(32))

BASE_DIR = Path(__file__).resolve().parent
BINARIES_DIR = BASE_DIR / "binaries"
DOWNLOADS_DIR = BASE_DIR / "downloads"
VALID_QUALITIES = ("best", "1080p", "720p", "480p", "360p")

# PW API Configuration (override via Railway Variables if endpoints change)
PW_API_BASE = os.environ.get("PW_API_BASE", "https://api.penpencil.co").rstrip("/")
PW_HEADERS_BASE = {
    "client-id": "5eb393ee95fab7468a79d189",
    "client-type": "WEB",
    "client-version": "1.0.0",
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Origin": "https://www.pw.live",
    "Referer": "https://www.pw.live/",
}

BENTO4_URL = "https://www.bok.net/Bento4/binaries/Bento4-SDK-1-6-0-641.x86_64-microsoft-win32.zip"
FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
NM3U8_RELEASES_API = "https://api.github.com/repos/nilaoda/N_m3u8DL-RE/releases"
HEADERS = {"User-Agent": "PW-Web-App/2.0"}

HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>PW Lecture Downloader</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: #0f0f0f;
      color: #f3f4f6;
      font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
      padding: 16px;
    }
    .card {
      width: 100%;
      max-width: 480px;
      background: #1a1a1a;
      border: 1px solid #2c2c2c;
      border-radius: 12px;
      padding: 20px;
    }
    .tabs {
      display: flex;
      gap: 8px;
      margin-bottom: 16px;
    }
    .tab {
      flex: 1;
      padding: 8px;
      background: #0f0f0f;
      border: 1px solid #333;
      color: #a1a1aa;
      border-radius: 8px;
      cursor: pointer;
      font-size: 13px;
      font-weight: 600;
    }
    .tab.active {
      background: #2563eb;
      border-color: #2563eb;
      color: #fff;
    }
    h1 { margin: 0 0 14px; font-size: 18px; }
    label { display: block; font-size: 12px; color: #a1a1aa; margin: 12px 0 4px; }
    input, select, button {
      width: 100%;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid #333;
      background: #0f0f0f;
      color: #f3f4f6;
      font-size: 14px;
    }
    button.primary {
      margin-top: 14px;
      background: #2563eb;
      border: none;
      font-weight: 600;
      cursor: pointer;
    }
    button.secondary {
      margin-top: 8px;
      background: #27272a;
      border: 1px solid #3f3f46;
      cursor: pointer;
      font-size: 13px;
    }
    button:disabled { opacity: 0.6; cursor: not-allowed; }
    .hidden { display: none; }
    #status { margin-top: 12px; font-size: 13px; color: #a1a1aa; min-height: 18px; word-break: break-word; }
    .list-item {
      padding: 10px;
      margin-top: 8px;
      background: #0f0f0f;
      border: 1px solid #2c2c2c;
      border-radius: 8px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 13px;
    }
    .list-item button {
      width: auto;
      padding: 6px 12px;
      margin: 0;
      font-size: 12px;
      background: #2563eb;
      border: none;
      flex-shrink: 0;
    }
  </style>
</head>
<body>
  <div class="card">
    <h1>PW Lecture Downloader</h1>

    <div class="tabs">
      <button class="tab active" id="tabLogin" type="button">Login with PW</button>
      <button class="tab" id="tabManual" type="button">Manual MPD</button>
    </div>

    <div id="panelLogin">
      <div id="stepPhone">
        <label for="phone">Registered Mobile Number (10 digits)</label>
        <input id="phone" type="tel" maxlength="10" placeholder="9876543210" />
        <button class="primary" id="sendOtpBtn" type="button">Send OTP</button>
      </div>

      <div id="stepOtp" class="hidden">
        <label for="otp">Enter OTP</label>
        <input id="otp" type="text" maxlength="6" placeholder="123456" />
        <button class="primary" id="verifyOtpBtn" type="button">Verify & Login</button>
        <button class="secondary" id="backPhoneBtn" type="button">Change Number</button>
      </div>

      <div id="stepLoggedIn" class="hidden">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <span style="font-size:13px;color:#86efac;">Logged in to PW</span>
          <button class="secondary" id="logoutBtn" type="button" style="width:auto;margin:0;padding:5px 10px;">Logout</button>
        </div>
        <label for="batchSelect">Your Batches</label>
        <select id="batchSelect"></select>
        <button class="secondary" id="loadSubjectsBtn" type="button">Load Subjects</button>

        <div id="subjectWrap" class="hidden">
          <label for="subjectSelect">Subjects</label>
          <select id="subjectSelect"></select>
          <button class="secondary" id="loadLecturesBtn" type="button">Load Lectures</button>
        </div>

        <label for="loginQuality">Quality</label>
        <select id="loginQuality">
          <option value="best">Best Available</option>
          <option value="1080p">1080p</option>
          <option value="720p" selected>720p</option>
          <option value="480p">480p</option>
          <option value="360p">360p</option>
        </select>

        <div id="lectureList"></div>
      </div>
    </div>

    <div id="panelManual" class="hidden">
      <form id="dlForm">
        <label for="mpd_url">MPD URL</label>
        <input id="mpd_url" type="url" required placeholder="https://.../master.mpd" />

        <label for="title">Lecture Title</label>
        <input id="title" type="text" placeholder="Electrostatics L1" />

        <label for="keys">Decryption Keys (comma separated, optional)</label>
        <input id="keys" type="text" placeholder="kid:key, kid2:key2" />

        <label for="quality">Quality</label>
        <select id="quality">
          <option value="best">Best Available</option>
          <option value="1080p">1080p</option>
          <option value="720p" selected>720p</option>
          <option value="480p">480p</option>
          <option value="360p">360p</option>
        </select>

        <button class="primary" id="submitBtn" type="submit">Download MP4</button>
      </form>
    </div>

    <div id="status"></div>
  </div>

  <script>
    const status = document.getElementById("status");
    const tabLogin = document.getElementById("tabLogin");
    const tabManual = document.getElementById("tabManual");
    const panelLogin = document.getElementById("panelLogin");
    const panelManual = document.getElementById("panelManual");

    tabLogin.onclick = () => {
      tabLogin.classList.add("active");
      tabManual.classList.remove("active");
      panelLogin.classList.remove("hidden");
      panelManual.classList.add("hidden");
    };
    tabManual.onclick = () => {
      tabManual.classList.add("active");
      tabLogin.classList.remove("active");
      panelManual.classList.remove("hidden");
      panelLogin.classList.add("hidden");
    };

    const stepPhone = document.getElementById("stepPhone");
    const stepOtp = document.getElementById("stepOtp");
    const stepLoggedIn = document.getElementById("stepLoggedIn");
    const batchSelect = document.getElementById("batchSelect");
    const subjectWrap = document.getElementById("subjectWrap");
    const subjectSelect = document.getElementById("subjectSelect");
    const lectureList = document.getElementById("lectureList");

    let currentPhone = "";

    async function checkSession() {
      const res = await fetch("/api/session");
      const data = await res.json();
      if (data.logged_in) {
        stepPhone.classList.add("hidden");
        stepOtp.classList.add("hidden");
        stepLoggedIn.classList.remove("hidden");
        loadBatches();
      }
    }

    document.getElementById("sendOtpBtn").onclick = async () => {
      currentPhone = document.getElementById("phone").value.trim();
      if (!/^\\d{10}$/.test(currentPhone)) {
        status.textContent = "Enter a valid 10-digit mobile number.";
        return;
      }
      status.textContent = "Sending OTP...";
      const res = await fetch("/api/send-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: currentPhone }),
      });
      const data = await res.json();
      if (!res.ok) {
        status.textContent = "Error: " + (data.error || "Could not send OTP.");
        return;
      }
      status.textContent = "OTP sent to +91 " + currentPhone;
      stepPhone.classList.add("hidden");
      stepOtp.classList.remove("hidden");
    };

    document.getElementById("backPhoneBtn").onclick = () => {
      stepOtp.classList.add("hidden");
      stepPhone.classList.remove("hidden");
    };

    document.getElementById("verifyOtpBtn").onclick = async () => {
      const otp = document.getElementById("otp").value.trim();
      status.textContent = "Verifying OTP...";
      const res = await fetch("/api/verify-otp", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ phone: currentPhone, otp }),
      });
      const data = await res.json();
      if (!res.ok) {
        status.textContent = "Error: " + (data.error || "Invalid OTP.");
        return;
      }
      status.textContent = "Logged in! Loading your batches...";
      stepOtp.classList.add("hidden");
      stepLoggedIn.classList.remove("hidden");
      loadBatches();
    };

    document.getElementById("logoutBtn").onclick = async () => {
      await fetch("/api/logout", { method: "POST" });
      stepLoggedIn.classList.add("hidden");
      stepPhone.classList.remove("hidden");
      lectureList.innerHTML = "";
      status.textContent = "Logged out.";
    };

    async function loadBatches() {
      const res = await fetch("/api/batches");
      const data = await res.json();
      if (!res.ok) {
        status.textContent = "Error loading batches: " + (data.error || "");
        return;
      }
      batchSelect.innerHTML = "";
      (data.batches || []).forEach((b) => {
        const opt = document.createElement("option");
        opt.value = b._id || b.id;
        opt.textContent = b.name || b.batchName || "Batch";
        batchSelect.appendChild(opt);
      });
      status.textContent = `Loaded ${(data.batches || []).length} batches.`;
    }

    document.getElementById("loadSubjectsBtn").onclick = async () => {
      const batchId = batchSelect.value;
      if (!batchId) return;
      status.textContent = "Loading subjects...";
      const res = await fetch(`/api/batches/${batchId}/subjects`);
      const data = await res.json();
      if (!res.ok) {
        status.textContent = "Error: " + (data.error || "Failed to load subjects.");
        return;
      }
      subjectSelect.innerHTML = "";
      (data.subjects || []).forEach((s) => {
        const opt = document.createElement("option");
        opt.value = s._id || s.id;
        opt.textContent = s.subject || s.name || "Subject";
        subjectSelect.appendChild(opt);
      });
      subjectWrap.classList.remove("hidden");
      status.textContent = `Loaded ${(data.subjects || []).length} subjects.`;
    };

    document.getElementById("loadLecturesBtn").onclick = async () => {
      const batchId = batchSelect.value;
      const subjectId = subjectSelect.value;
      if (!batchId || !subjectId) return;
      status.textContent = "Loading lectures...";
      const res = await fetch(`/api/batches/${batchId}/subjects/${subjectId}/lectures`);
      const data = await res.json();
      if (!res.ok) {
        status.textContent = "Error: " + (data.error || "Failed to load lectures.");
        return;
      }
      lectureList.innerHTML = "";
      (data.lectures || []).forEach((lec) => {
        const row = document.createElement("div");
        row.className = "list-item";
        const span = document.createElement("span");
        span.textContent = lec.topic || lec.name || "Lecture";
        const btn = document.createElement("button");
        btn.textContent = "Download";
        btn.onclick = () => triggerDownload({
          mpd_url: lec.url || "",
          title: lec.topic || lec.name || "PW_Lecture",
          keys: lec.keys || "",
          quality: document.getElementById("loginQuality").value,
        });
        row.appendChild(span);
        row.appendChild(btn);
        lectureList.appendChild(row);
      });
      status.textContent = `Found ${(data.lectures || []).length} lectures.`;
    };

    async function triggerDownload(payload) {
      if (!payload.mpd_url) {
        status.textContent = "No playable URL returned for this lecture. Use the Manual MPD tab if needed.";
        return;
      }
      status.textContent = `Downloading "${payload.title}"... please wait.`;
      try {
        const res = await fetch("/download", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({ error: "Download failed." }));
          throw new Error(err.error || "Download failed.");
        }
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${payload.title || "PW_Lecture"}.mp4`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        status.textContent = "Done! Your download has started.";
      } catch (err) {
        status.textContent = "Error: " + err.message;
      }
    }

    document.getElementById("dlForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const btn = document.getElementById("submitBtn");
      btn.disabled = true;
      await triggerDownload({
        mpd_url: document.getElementById("mpd_url").value.trim(),
        title: document.getElementById("title").value.trim(),
        keys: document.getElementById("keys").value.trim(),
        quality: document.getElementById("quality").value,
      });
      btn.disabled = false;
    });

    checkSession();
  </script>
</body>
</html>
"""


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned[:120] or "PW_Lecture"


def get_binary_paths() -> dict[str, Path]:
    if os.name == "nt":
        return {
            "n_m3u8dl": BINARIES_DIR / "N_m3u8DL-RE.exe",
            "mp4decrypt": BINARIES_DIR / "mp4decrypt.exe",
            "ffmpeg": BINARIES_DIR / "ffmpeg.exe",
        }
    return {
        "n_m3u8dl": Path(shutil.which("N_m3u8DL-RE") or (BINARIES_DIR / "N_m3u8DL-RE")),
        "mp4decrypt": Path(shutil.which("mp4decrypt") or (BINARIES_DIR / "mp4decrypt")),
        "ffmpeg": Path(shutil.which("ffmpeg") or (BINARIES_DIR / "ffmpeg")),
    }


def _extract_exe(url: str, target_name: str, dest: Path) -> None:
    resp = requests.get(url, headers=HEADERS, timeout=120)
    resp.raise_for_status()
    target_lower = target_name.lower()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        for member in zf.namelist():
            if Path(member).name.lower() == target_lower and not member.endswith("/"):
                with zf.open(member) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                return
    raise RuntimeError(f"{target_name} not found in archive.")


def ensure_binaries() -> None:
    BINARIES_DIR.mkdir(parents=True, exist_ok=True)
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    paths = get_binary_paths()
    if os.name == "nt":
        if not paths["n_m3u8dl"].exists():
            releases = requests.get(NM3U8_RELEASES_API, headers=HEADERS, timeout=20).json()
            win_url = next(
                a["browser_download_url"]
                for r in releases
                for a in r.get("assets", [])
                if "win-x64" in a.get("name", "").lower() and a.get("name", "").lower().endswith(".zip")
            )
            _extract_exe(win_url, "N_m3u8DL-RE.exe", paths["n_m3u8dl"])
        if not paths["mp4decrypt"].exists():
            _extract_exe(BENTO4_URL, "mp4decrypt.exe", paths["mp4decrypt"])
        if not paths["ffmpeg"].exists():
            _extract_exe(FFMPEG_URL, "ffmpeg.exe", paths["ffmpeg"])


def _pw_headers() -> dict[str, str]:
    headers = dict(PW_HEADERS_BASE)
    token = session.get("pw_token")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def build_cmd(mpd_url: str, job_dir: Path, save_name: str, keys: list[str], quality: str) -> list[str]:
    bins = get_binary_paths()
    height_map = {"1080p": "1080", "720p": "720", "480p": "480", "360p": "360"}
    q_args = (
        ["-sv", f'res=".*x{height_map[quality]}":for=best', "-sa", "best"]
        if quality in height_map
        else ["-sv", "best", "-sa", "best"]
    )
    cmd = [
        str(bins["n_m3u8dl"]),
        mpd_url,
        "--save-dir", str(job_dir),
        "--tmp-dir", str(job_dir / "work"),
        "--save-name", save_name,
        "--decryption-binary-path", str(bins["mp4decrypt"]),
        "--ffmpeg-binary-path", str(bins["ffmpeg"]),
        "--concurrent-download",
        "--append-url-params",
        "--download-retry-count", "5",
        "--thread-count", "20",
        "--del-after-done",
        "--no-ansi-color",
        "--no-log",
        "-M", "format=mp4",
        "--header", "user-agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "--header", "referer: https://www.pw.live/",
        "--header", "origin: https://www.pw.live",
        "--header", "accept: */*",
    ] + q_args
    for k in keys:
        if k.strip():
            cmd.extend(["--key", k.strip()])
    return cmd


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/health")
def health():
    bins = get_binary_paths()
    return jsonify({"ok": True, "binaries": {k: p.exists() for k, p in bins.items()}})


@app.route("/api/session")
def api_session():
    return jsonify({"logged_in": bool(session.get("pw_token"))})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.pop("pw_token", None)
    return jsonify({"ok": True})


@app.route("/api/send-otp", methods=["POST"])
def api_send_otp():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone", "")).strip()
    if not re.match(r"^\d{10}$", phone):
        return jsonify({"error": "Invalid 10-digit phone number."}), 400
    try:
        r = requests.post(
            f"{PW_API_BASE}/v1/users/get-otp",
            headers=_pw_headers(),
            json={"username": phone, "countryCode": "+91", "organizationId": "5eb393ee95fab7468a79d189"},
            timeout=15,
        )
        if r.status_code not in (200, 201):
            return jsonify({"error": f"PW API error ({r.status_code}): {r.text[:160]}"}), 400
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/verify-otp", methods=["POST"])
def api_verify_otp():
    data = request.get_json(silent=True) or {}
    phone = str(data.get("phone", "")).strip()
    otp = str(data.get("otp", "")).strip()
    if not phone or not otp:
        return jsonify({"error": "Phone and OTP are required."}), 400
    try:
        r = requests.post(
            f"{PW_API_BASE}/v3/oauth/token",
            headers=_pw_headers(),
            json={
                "username": phone,
                "otp": otp,
                "client_id": "system-admin",
                "client_secret": "system-admin",
                "grant_type": "password",
                "organizationId": "5eb393ee95fab7468a79d189",
            },
            timeout=15,
        )
        body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        token = (body.get("data") or {}).get("access_token") or body.get("access_token")
        if not token:
            return jsonify({"error": body.get("error", {}).get("message") or f"Login failed ({r.status_code})."}), 401
        session["pw_token"] = token
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/batches")
def api_batches():
    if not session.get("pw_token"):
        return jsonify({"error": "Not logged in."}), 401
    try:
        r = requests.get(f"{PW_API_BASE}/v3/batches/my-batches?mode=1&amount=paid&page=1", headers=_pw_headers(), timeout=15)
        body = r.json()
        return jsonify({"batches": body.get("data") or []})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/batches/<batch_id>/subjects")
def api_subjects(batch_id: str):
    if not session.get("pw_token"):
        return jsonify({"error": "Not logged in."}), 401
    try:
        r = requests.get(f"{PW_API_BASE}/v3/batches/{batch_id}/details", headers=_pw_headers(), timeout=15)
        data = (r.json().get("data") or {})
        return jsonify({"subjects": data.get("subjects") or []})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/batches/<batch_id>/subjects/<subject_id>/lectures")
def api_lectures(batch_id: str, subject_id: str):
    if not session.get("pw_token"):
        return jsonify({"error": "Not logged in."}), 401
    try:
        r = requests.get(
            f"{PW_API_BASE}/v2/batches/{batch_id}/subject/{subject_id}/contents?page=1&contentType=videos",
            headers=_pw_headers(),
            timeout=15,
        )
        items = r.json().get("data") or []
        lectures = [
            {
                "id": item.get("_id"),
                "topic": item.get("topic") or "Lecture",
                "url": item.get("url") or (item.get("videoDetails") or {}).get("videoUrl") or "",
            }
            for item in items
        ]
        return jsonify({"lectures": lectures})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/download", methods=["POST"])
def download():
    data = request.get_json(silent=True) or {}
    mpd_url = str(data.get("mpd_url", "")).strip()
    title = sanitize_filename(str(data.get("title", "")))
    raw_keys = str(data.get("keys", "")).strip()
    quality = str(data.get("quality", "720p")).strip().lower()

    if not mpd_url.startswith(("http://", "https://")):
        return jsonify({"error": "Invalid MPD URL."}), 400
    if quality not in VALID_QUALITIES:
        quality = "720p"

    keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
    job_dir = DOWNLOADS_DIR / uuid.uuid4().hex[:8]
    job_dir.mkdir(parents=True, exist_ok=True)

    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        cmd = build_cmd(mpd_url, job_dir, title, keys, quality)
        proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=creationflags)
        out_mp4 = job_dir / f"{title}.mp4"

        if (proc.returncode != 0 or not out_mp4.exists()) and quality != "best":
            cmd = build_cmd(mpd_url, job_dir, title, keys, "best")
            proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=creationflags)

        if proc.returncode != 0 or not out_mp4.exists():
            shutil.rmtree(job_dir, ignore_errors=True)
            return jsonify({"error": "Download failed. Check your MPD URL or keys."}), 500
    except Exception as exc:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({"error": str(exc)}), 500

    @after_this_request
    def cleanup(response):
        shutil.rmtree(job_dir, ignore_errors=True)
        return response

    return send_file(
        str(out_mp4),
        as_attachment=True,
        download_name=f"{title}.mp4",
        mimetype="video/mp4",
    )


ensure_binaries()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
