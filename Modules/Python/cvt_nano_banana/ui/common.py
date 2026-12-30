"""What the windows share: CVT's colours (charcoal with teal accents), the event loop, headings."""

import time

from ..common import BRAND, SCRIPT_TITLE, VERSION

WINDOW_STYLE = """
QWidget { background-color: rgb(46, 58, 66); color: rgb(233, 239, 242); }
QLineEdit, QTextEdit, QComboBox {
    background-color: rgb(31, 40, 46); border: 1px solid rgb(76, 95, 107);
    border-radius: 3px; padding: 2px 4px; }
QLineEdit:focus, QTextEdit:focus, QComboBox:focus { border: 1px solid rgb(34, 184, 174); }
QComboBox QAbstractItemView { background-color: rgb(31, 40, 46);
    selection-background-color: rgb(26, 140, 132); }
QPushButton { background-color: rgb(59, 73, 82); border: 1px solid rgb(76, 95, 107);
    border-radius: 4px; padding: 4px 14px; }
QPushButton:hover { background-color: rgb(70, 86, 96); }
QPushButton:pressed { background-color: rgb(50, 62, 70); }
QPushButton:default { background-color: rgb(34, 184, 174); border: 1px solid rgb(34, 184, 174);
    color: rgb(255, 255, 255); }
QPushButton:default:hover { background-color: rgb(46, 204, 193); }
"""
HEADING_STYLE = "color: rgb(95, 224, 212); font-size: 11px; font-weight: bold;"
DIVIDER_STYLE = "min-height: 1px; max-height: 1px; background-color: rgb(76, 95, 107);"
SECTION_LINE_STYLE = (" border-top: 1px solid rgb(76, 95, 107);"
                      " margin-top: 6px; padding-top: 8px;")
HINT_STYLE = "color: rgb(150, 165, 174);"
WARNING_STYLE = "color: rgb(230, 170, 60);"
BIG_DONE_STYLE = "color: rgb(255, 150, 40); font-size: 20px; font-weight: bold;"
BIG_WARNING_STYLE = "color: rgb(230, 170, 60); font-size: 16px; font-weight: bold;"
BIG_FAIL_STYLE = "color: rgb(255, 95, 90); font-size: 18px; font-weight: bold;"

# Resolve keeps a script's windows after the script ends. An event from a window made by another
# dispatcher (an earlier window of this run, or of an earlier run) makes RunLoop raise KeyError 'On'
# and the window vanishes. So every window of a run is built on one dispatcher, and the loop is
# started again when such an event stops it.
_DISPATCHER = []


def ui_dispatcher(fusion, bmd):
    """The one UIDispatcher every window of this run is built on."""
    if not _DISPATCHER:
        _DISPATCHER.append(bmd.UIDispatcher(fusion.UIManager))
    return _DISPATCHER[0]


class WindowLoop(object):
    """Runs a window's event loop until exit() is called. A stray event that stops the loop is
    printed and the loop goes on; it gives up only after a minute of nothing but interruptions."""

    def __init__(self, disp):
        self.disp = disp
        self.done = False

    def exit(self):
        self.done = True
        self.disp.ExitLoop()

    def run(self, win):
        give_up_at = time.time() + 60
        while not self.done and time.time() < give_up_at:
            started = time.time()
            try:
                self.disp.RunLoop()
            except Exception as e:  # an event for another window must not end this one
                print("%s: window event loop interrupted (%r); it carries on." % (SCRIPT_TITLE, e))
            if time.time() - started > 2:
                give_up_at = time.time() + 60  # it was working: start the minute again
            if not self.done:
                try:
                    win.Show()
                except Exception:
                    pass
                time.sleep(0.05)
        return self.done


def window_title(name=None):
    """Script name and version first, then the brand."""
    return "%s - v%s  |  %s" % (name or SCRIPT_TITLE, VERSION, BRAND)


def section_heading(ui, title, first=False):
    style = HEADING_STYLE if first else HEADING_STYLE + SECTION_LINE_STYLE
    return ui.Label({"Text": title.upper(), "Weight": 0, "StyleSheet": style})


def button_divider(ui, width):
    return [
        ui.VGap(4, 0),
        ui.Label({"Weight": 0, "Text": "", "StyleSheet": DIVIDER_STYLE,
                  "MinimumSize": [width, 1], "MaximumSize": [4000, 1]}),
        ui.VGap(4, 0),
    ]


def progress_squares(fraction, count=20):
    """The progress bar as a row of squares that fill up, with the percent."""
    percent = max(0, min(100, int(fraction * 100)))
    filled = count * percent // 100
    return "%s%s   %d%%" % ("\u25a0" * filled, "\u25a1" * (count - filled), percent)
