"""Runtime hook PyInstallera (tylko build Linux): libstdc++ z maszyny budującej (Ubuntu 22.04) jest starsza niż
ta, której wymagają sterowniki Mesa na nowszych dystrybucjach. Załadowana pierwsza psuje OpenGL
("Couldn't find matching GLX visual"). Usuwamy ją z rozpakowanego bundla, gdy systemowa jest co najmniej tak nowa."""
import glob, os, re, sys


def glibcxx(path):
    """Najwyższa wersja GLIBCXX_3.4.N w bibliotece, 0 gdy nie da się odczytać."""
    try:
        with open(path, "rb") as f:
            return max((int(n) for n in re.findall(rb"GLIBCXX_3\.4\.(\d+)", f.read())), default=0)
    except OSError:
        return 0


def drop_bundled():
    bundled = os.path.join(getattr(sys, "_MEIPASS", ""), "libstdc++.so.6")
    system = glob.glob("/usr/lib*/libstdc++.so.6") + glob.glob("/usr/lib*/*-linux-gnu/libstdc++.so.6")
    if os.path.exists(bundled) and any(glibcxx(p) >= glibcxx(bundled) for p in system):
        try:
            os.remove(bundled)
        except OSError:
            pass


if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
    drop_bundled()
