import builtins
import datetime
import json
import os
import runpy
import sys
import traceback

LOG_PATH = os.environ.get("PYTHON_FULL_LOG", "full_activity.log")
LOG_INPUT_VALUES = os.environ.get("LOG_INPUT_VALUES", "1") == "1"

log_file = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
_orig_input = builtins.input


def write_log(event_type: str, detail: str):
    ts = datetime.datetime.now().isoformat(timespec="milliseconds")
    log_file.write(f"{ts} | {event_type:<12} | {detail}\n")
    log_file.flush()


def logged_input(prompt=""):
    # Prompt'un terminalde hemen görünmesini sağla
    if prompt:
        sys.stdout.write(str(prompt))
        sys.stdout.flush()
    write_log("INPUT_WAIT", f"prompt={prompt!r}")
    # Standart input fonksiyonunu çağırarak kullanıcının yazmasını bekle
    val = _orig_input("")
    if LOG_INPUT_VALUES:
        write_log("INPUT_VAL", f"value={val!r}")
    else:
        write_log("INPUT_VAL", f"length={len(val)}")
    return val


def audit_hook(event: str, args: tuple):
    if event in ("open", "file") and args and str(args[0]) == os.path.abspath(LOG_PATH):
        return
    try:
        safe_args = repr(args)
        if len(safe_args) > 600:
            safe_args = safe_args[:600] + "...(truncated)"
        write_log(f"AUDIT:{event}", safe_args)
    except Exception:
        pass


builtins.input = logged_input
sys.addaudithook(audit_hook)

if len(sys.argv) < 2:
    print("Kullanım: python -u logger_runner.py <hedef_betik.py> [argümanlar...]")
    sys.exit(1)

target_script = sys.argv[1]
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(os.path.abspath(target_script)))

write_log("START", json.dumps({"script": os.path.abspath(target_script), "argv": sys.argv}, ensure_ascii=False))

try:
    runpy.run_path(target_script, run_name="__main__")
    write_log("EXIT", "code=0")
except SystemExit as exc:
    write_log("EXIT", f"SystemExit({exc.code})")
    raise
except Exception:
    write_log("ERROR", traceback.format_exc())
    raise
finally:
    builtins.input = _orig_input
    log_file.close()
