"""Runs inside the private Whisper environment. One JSON request per line on stdin, one JSON reply per line on stdout."""
import json
import os
import sys


def main() -> None:
    out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)                                            # libraries that print must not break the protocol
    model, loaded = None, ""
    for line in sys.stdin:
        try:
            req = json.loads(line)
            from faster_whisper import WhisperModel
            if req["model"] != loaded:
                model = WhisperModel(req["model"], device="cpu", compute_type="int8", download_root=req["models_dir"])
                loaded = req["model"]
            text = ""
            if req.get("path"):
                segments, _ = model.transcribe(req["path"], language=req.get("lang") or None, beam_size=1,
                                               vad_filter=True, condition_on_previous_text=False)
                text = " ".join(s.text.strip() for s in segments if s.no_speech_prob < 0.6)
            reply = {"ok": True, "text": text}
        except Exception as exc:                             # report everything to the parent; keep serving
            reply = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
        out.write(json.dumps(reply, ensure_ascii=False) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
