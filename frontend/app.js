"use strict";

// 백엔드 주소. 배포 때는 window.LITKEY_API 로 덮어쓰거나 이 값을 바꾼다.
const API_BASE = window.LITKEY_API || "http://localhost:8080";
const POLL_MS = 2000;

// ------------------------------------------------------------------ 공통
const $ = (sel) => document.querySelector(sel);

function notice(msg, isError) {
  const el = $("#notice");
  el.textContent = msg;
  el.classList.toggle("err", !!isError);
  el.hidden = false;
}
function clearNotice() { $("#notice").hidden = true; }

function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }

// 응답에서 오류 메시지 꺼내기
async function errorText(res) {
  try {
    const body = await res.json();
    return body.error || body.detail || `오류 (${res.status})`;
  } catch {
    return `오류 (${res.status})`;
  }
}

// base64 → Blob (다운로드용)
function b64ToBlob(b64) {
  const bytes = atob(b64);
  const arr = new Uint8Array(bytes.length);
  for (let i = 0; i < bytes.length; i++) arr[i] = bytes.charCodeAt(i);
  return new Blob([arr], { type: "application/octet-stream" });
}

function download(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

// 백엔드에 못 닿으면(네트워크 오류) 데모 모드로 전환
function isNetworkError(e) {
  return e instanceof TypeError;
}

// ------------------------------------------------------------------ 탭
document.querySelectorAll(".tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("is-active"));
    document.querySelectorAll(".panel").forEach((p) => p.classList.remove("is-active"));
    tab.classList.add("is-active");
    $("#panel-" + tab.dataset.tab).classList.add("is-active");
    clearNotice();
  });
});

// ------------------------------------------------------------------ 잠그기
$("#lock-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearNotice();
  const file = $("#lock-file").files[0];
  if (!file) return;
  const mode = $("#lock-mode").value;

  $("#lock-result").hidden = true;
  $("#lock-progress").hidden = false;
  $("#lock-progress-text").textContent = "작업을 시작하는 중…";

  try {
    const fd = new FormData();
    fd.append("file", file);
    if (mode) fd.append("mode", mode);

    const res = await fetch(`${API_BASE}/api/lock`, { method: "POST", body: fd });
    if (!res.ok) throw new Error(await errorText(res));
    const { jobId } = await res.json();

    // 상태 폴링
    $("#lock-progress-text").textContent = "문장을 짓는 중입니다… (최대 1분)";
    let job;
    while (true) {
      await sleep(POLL_MS);
      const sres = await fetch(`${API_BASE}/api/jobs/${jobId}`);
      if (!sres.ok) throw new Error(await errorText(sres));
      job = await sres.json();
      if (job.status === "DONE") break;
      if (job.status === "FAILED") throw new Error(job.error || "생성에 실패했어요.");
    }

    // 결과 받기 (한 번만)
    const rres = await fetch(`${API_BASE}/api/jobs/${jobId}/result`);
    if (!rres.ok) throw new Error(await errorText(rres));
    const r = await rres.json();

    showLockResult(r.publicSentence, r.key, job.bits, r.lockedB64, file.name);
  } catch (err) {
    if (isNetworkError(err)) {
      demoLock(file, mode);
    } else {
      $("#lock-progress").hidden = true;
      notice(err.message, true);
    }
  }
});

function showLockResult(publicSentence, key, bits, lockedB64, originalName) {
  $("#lock-progress").hidden = true;
  $("#lock-public").textContent = publicSentence;
  $("#lock-key").textContent = key;
  $("#lock-meta").textContent = bits ? `경로 크기 약 ${Number(bits).toFixed(1)}비트` : "";
  $("#lock-result").hidden = false;

  $("#lock-download").onclick = () => {
    const blob = lockedB64 ? b64ToBlob(lockedB64) : new Blob(["(데모)"], { type: "text/plain" });
    download(blob, originalName + ".locked");
  };
}

$("#lock-copy").addEventListener("click", async () => {
  const key = $("#lock-key").textContent;
  try {
    await navigator.clipboard.writeText(key);
    $("#lock-copy").textContent = "복사됨";
    setTimeout(() => ($("#lock-copy").textContent = "복사"), 1500);
  } catch {
    notice("복사하지 못했어요. 직접 선택해 복사해 주세요.", true);
  }
});

// ------------------------------------------------------------------ 열기
$("#unlock-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearNotice();
  const file = $("#unlock-file").files[0];
  const key = $("#unlock-key").value.trim();
  if (!file || !key) return;

  $("#unlock-done").hidden = true;
  $("#unlock-progress").hidden = false;

  try {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("key", key);
    const res = await fetch(`${API_BASE}/api/unlock`, { method: "POST", body: fd });
    if (!res.ok) throw new Error(await errorText(res));

    const blob = await res.blob();
    const outName = file.name.replace(/\.locked$/, "") || "opened";
    download(blob, outName);
    $("#unlock-progress").hidden = true;
    $("#unlock-done").innerHTML = `열었어요. <strong>${outName}</strong> 내려받기가 시작됩니다.`;
    $("#unlock-done").hidden = false;
  } catch (err) {
    $("#unlock-progress").hidden = true;
    if (isNetworkError(err)) {
      notice("데모 모드: 백엔드에 연결되지 않아 실제로 열지는 못했어요.", false);
    } else {
      notice(err.message, true);
    }
  }
});

// ------------------------------------------------------------------ 수수께끼
$("#riddle-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  clearNotice();
  const file = $("#riddle-file").files[0];
  if (!file) return;
  $("#riddle-result").hidden = true;

  try {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(`${API_BASE}/api/riddle`, { method: "POST", body: fd });
    if (!res.ok) throw new Error(await errorText(res));
    const { publicSentence } = await res.json();
    $("#riddle-public").textContent = publicSentence || "(공개 문장이 없어요)";
    $("#riddle-result").hidden = false;
  } catch (err) {
    if (isNetworkError(err)) {
      $("#riddle-public").textContent = DEMO_SENTENCE;
      $("#riddle-result").hidden = false;
      notice("데모 모드: 백엔드에 연결되지 않아 예시 문장을 보여줍니다.", false);
    } else {
      notice(err.message, true);
    }
  }
});

// ------------------------------------------------------------------ 데모 (백엔드 없을 때)
const DEMO_SENTENCE =
  "그 사람은 떠난 이가 그리워 부르는 노래임을 알았고, 이별의 슬픔과 남은 사랑을 가만히 들여다보았다.";

function demoLock(file, mode) {
  notice("데모 모드: 백엔드에 연결되지 않아 예시로 보여줍니다.", false);
  $("#lock-progress-text").textContent = "예시 문장을 짓는 중…";
  setTimeout(() => {
    showLockResult(DEMO_SENTENCE, "v1-dEmoKey-AB12", 33.4, "", file.name);
  }, 900);
}
