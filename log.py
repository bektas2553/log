import builtins
import datetime
import json
import os
import runpy
import sys
import traceback

LOG_FILE = os.environ.get("NEXUS_LOG_FILE", "nexus_x_trace.log")
MASK_SENSITIVE = os.environ.get("NEXUS_MASK_INPUTS", "0") == "1"

_fp = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
_orig_input = builtins.input


def log_event(category: str, message: str):
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    _fp.write(f"[{now}] [{category:<14}] {message}\n")
    _fp.flush()


def classify_prompt(prompt_text: str) -> str:
    low = prompt_text.lower()
    if "access key" in low:
        return "TOOL_KEY"
    if "select (1/2/3/4)" in low or "select (2/3/4)" in low:
        return "ACCOUNT_MODE"
    if "email" in low:
        return "EMAIL"
    if "password" in low:
        return "PASSWORD"
    if "select option" in low:
        return "MENU_OPTION"
    return "GENERIC"


def hooked_input(prompt=""):
    text = str(prompt)
    if text:
        sys.stdout.write(text)
        sys.stdout.flush()

    kind = classify_prompt(text)
    log_event("INPUT_PROMPT", f"type={kind} prompt={text!r}")

    user_val = _orig_input("")
    if MASK_SENSITIVE and kind in ("TOOL_KEY", "EMAIL", "PASSWORD"):
        log_event("INPUT_VALUE", f"type={kind} value=<MASKED len={len(user_val)}>")
    else:
        log_event("INPUT_VALUE", f"type={kind} value={user_val!r}")
    return user_val


def nexus_audit_hook(event: str, args: tuple):
    # Kendi log dosyamıza yazarken oluşan iç open olaylarını atla
    if event in ("open", "file") and args and os.path.abspath(str(args[0])) == os.path.abspath(LOG_FILE):
        return

    important_events = {
        "socket.connect",
        "socket.bind",
        "dns.getaddrinfo",
        "urllib.request",
        "http.client.send",
        "http.client.connect",
        "open",
        "os.system",
        "os.exec",
        "subprocess.Popen",
        "webbrowser.open",
    }

    if event not in important_events and not event.startswith("socket."):
        return

    try:
        rendered = repr(args)
        if len(rendered) > 500:
            rendered = rendered[:500] + "...<truncated>"
        log_event(f"SYS:{event}", rendered)
    except Exception:
        pass


def main():
    if len(sys.argv) < 2:
        print("Kullanım: python -u nexus_watcher.py <nexus_betigi.py> [argümanlar...]")
        sys.exit(1)

    target = sys.argv[1]
    if not os.path.exists(target):
        print(f"Hedef dosya bulunamadı: {target}")
        sys.exit(1)

    sys.argv = sys.argv[1:]
    target_dir = os.path.dirname(os.path.abspath(target))
    if target_dir not in sys.path:
        sys.path.insert(0, target_dir)

    builtins.input = hooked_input
    sys.addaudithook(nexus_audit_hook)

    log_event(
        "SESSION_START",
        json.dumps(
            {
                "target": os.path.abspath(target),
                "argv": sys.argv,
                "cwd": os.getcwd(),
            },
            ensure_ascii=False,
        ),
    )

    try:
        runpy.run_path(target, run_name="__main__")
        log_event("SESSION_END", "exit_code=0")
    except SystemExit as exc:
        log_event("SESSION_END", f"SystemExit(code={exc.code!r})")
        raise
    except Exception:
        log_event("SESSION_ERROR", traceback.format_exc().strip())
        raise
    finally:
        builtins.input = _orig_input
        _fp.close()


if __name__ == "__main__":
    main()
