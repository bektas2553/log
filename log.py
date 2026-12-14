import datetime
import json
import os
import runpy
import sys
import traceback

LOG_PATH = os.environ.get("PYTHON_FULL_LOG", "full_activity.log")
TRACE_LINES = os.environ.get("TRACE_LINES", "0") == "1"

log_file = open(LOG_PATH, "a", encoding="utf-8", buffering=1)


def write_log(event_type: str, detail: str):
    ts = datetime.datetime.now().isoformat(timespec="milliseconds")
    log_file.write(f"{ts} | {event_type:<12} | {detail}\n")


def audit_hook(event: str, args: tuple):
    # Kendi log dosyamıza yazarken sonsuz döngüye girmemek için hafif filtreleme
    if event in ("open", "file") and args and str(args[0]) == os.path.abspath(LOG_PATH):
        return
    try:
        safe_args = repr(args)
        if len(safe_args) > 600:
            safe_args = safe_args[:600] + "...(truncated)"
        write_log(f"AUDIT:{event}", safe_args)
    except Exception:
        pass


def line_tracer(frame, event, arg):
    if event != "line":
        return line_tracer
    code = frame.f_code
    filename = code.co_filename
    # Standart kütüphane ve site-packages gürültüsünü azaltmak istersen buraya filtre koyabilirsin
    if "site-packages" in filename or filename.startswith("<"):
        return line_tracer
    write_log("LINE", f"{filename}:{frame.f_lineno} in {code.co_name}")
    return line_tracer


sys.addaudithook(audit_hook)
if TRACE_LINES:
    sys.settrace(line_tracer)

if len(sys.argv) < 2:
    print("Kullanım: python logger_runner.py <hedef_betik.py> [argümanlar...]")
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
    log_file.close()
