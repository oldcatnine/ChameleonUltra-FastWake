"""Compile the real wake, LED, tag-mode and sleep paths against a host HAL."""
import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "firmware/application/src"


def functions(code, *names):
    parts = []
    for name in names:
        match = re.search(r"^(?:static )?(?:void|bool) " + name + r"\([^\n]*\) \{.*?^\}",
                          code, re.M | re.S)
        if not match:
            raise ValueError(f"Missing firmware function {name}")
        parts.append(match[0])
    return "\n".join(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="cc")
    parser.add_argument("--baseline", action="store_true", help="measure the unmodified upstream-6009a5f tag")
    args = parser.parse_args()

    def source(file):
        path = SRC / file
        if args.baseline:
            return subprocess.check_output(
                ["git", "show", "upstream-6009a5f:" + path.relative_to(ROOT).as_posix()],
                cwd=ROOT, encoding="utf-8")
        return path.read_text(encoding="utf-8")

    app, radio = source("app_main.c"), source("rfid_main.c")
    # The host HAL already defines this ISR-shared variable as in app_main.c.
    radio = radio.replace("extern bool m_is_field_on;", "")
    led = source("rgb_marquee.c")
    # ISO C requires constant expressions for case labels. Upstream uses GCC's
    # folding of local const integers in both symmetric LED functions.
    led = re.sub(r"const uint8_t (half_leds|slide_leds|solid_leds|length) = ([^;]+);",
                 r"enum { \1 = \2 };", led)
    sleep = source("utils/syssleep.c")
    # Cut only at hardware boundaries. Retain the actual animation loops, dispatch
    # order, timer checks, and calls to the first peripheral-sensing entry point.
    start = app.index("    check_wakeup_src();", app.index("int main(void)"))
    boot = app[start:app.index("// usbd event listener", start)]
    shutdown = functions(app, "system_off_enter").split("    // Disable the HF NFC event first")[0]
    generated = [
        source("utils/syssleep.h"),
        functions(led, "rgb_marquee_sweep_to", "rgb_marquee_symmetric_out",
                  "rgb_marquee_symmetric_in", "rgb_marquee_sweep_from_to", "rgb_marquee_sweep_fade"),
        sleep[sleep.index("static volatile bool m_system_off_enter"):],
        radio[radio.index("device_mode_t rfid_state"):radio.index("void light_up_by_slot")].rsplit("/**", 1)[0],
        functions(radio, "light_up_by_slot"),
        functions(app, "is_field_wakeup") if "is_field_wakeup(" in app else "",
        functions(app, "check_wakeup_src"),
        "static void boot(void) {\n" + boot + "\n}",
        shutdown + "    powering_down = true;\n}\n",
    ]
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="wake-", dir=ROOT / "build") as tmp:
        path = Path(tmp)
        (path / "paths.h").write_text("\n".join(generated), encoding="utf-8")
        exe = path / ("wake.exe" if os.name == "nt" else "wake")
        cmd = [args.cc, "-Wall", "-I", str(path), str(ROOT / "firmware/tests/wake.c"), "-o", str(exe)]
        if args.baseline:
            cmd.append("-DBASELINE")
        subprocess.run(cmd, check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
