"""WC3 Access.exe: the whole mod. It waits for Warcraft III and reads its menus and matches
from outside the game."""
import ctypes
import sys

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)   # real pixels for the game window
except Exception:
    pass

if __name__ == "__main__":
    import main
    main.main()
