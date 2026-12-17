"""A small full-screen terminal interface made of one screen per question.

Keys on every screen: Enter accepts, Esc goes back, Ctrl-L redraws,
Ctrl-C quits.
"""

import curses
import locale
import os
import textwrap


class Back(Exception):
    """The user wants to return to the previous question."""


class Unavailable(Exception):
    """The terminal cannot show full-screen programs."""


def run(function, color=True):
    """Call function(ui) with the terminal in full-screen mode."""
    locale.setlocale(locale.LC_ALL, "")
    # otherwise curses waits a second after Esc
    os.environ.setdefault("ESCDELAY", "25")
    try:
        curses.setupterm()
        usable = curses.tigetstr("cup") and curses.tigetstr("clear")
    except curses.error:
        usable = False
    if not usable:
        raise Unavailable("the terminal type %r cannot show full-screen "
                          "programs" % os.getenv("TERM", ""))
    return curses.wrapper(lambda screen: function(UI(screen, color)))


class UI:
    def __init__(self, screen, color):
        self.screen = screen
        self.colors = {}
        self._cursor(0)
        if color and curses.has_colors():
            background = curses.COLOR_BLACK
            try:
                curses.use_default_colors()
                background = -1
            except curses.error:
                pass
            for (number, name, foreground) in (
                    (1, "ok", curses.COLOR_GREEN),
                    (2, "note", curses.COLOR_YELLOW),
                    (3, "FAIL", curses.COLOR_RED),
                    (4, "head", curses.COLOR_CYAN)):
                curses.init_pair(number, foreground, background)
                self.colors[name] = curses.color_pair(number)

    @staticmethod
    def _cursor(visible):
        try:
            curses.curs_set(visible)
        except curses.error:
            pass

    def _put(self, y, x, text, attr=0):
        (height, width) = self.screen.getmaxyx()
        if 0 <= y < height and x < width:
            try:
                self.screen.addnstr(y, x, text, width - x, attr)
            except curses.error:
                pass    # the bottom right corner cannot be written

    def _key(self):
        """Return a character, or an int for a special key."""
        try:
            key = self.screen.get_wch()
        except curses.error:
            return None
        if key == "\x1b":
            return self._escape()
        if key == "\x0c":
            self.screen.clear()
            return None
        return {"\r": "\n", curses.KEY_ENTER: "\n"}.get(key, key)

    def _escape(self):
        """Tell the Esc key from cursor keys in the form that terminfo does
        not list: terminals differ in whether they send ESC [ or ESC O."""
        sequence = ""
        self.screen.timeout(25)
        try:
            while len(sequence) < 8:
                key = self.screen.get_wch()
                if not isinstance(key, str):
                    break
                sequence += key
                if sequence[0] not in "[O" or \
                        (len(sequence) > 1 and (key.isalpha() or key == "~")):
                    break
        except curses.error:
            pass
        finally:
            self.screen.timeout(-1)
        if not sequence:
            raise Back()
        return {"A": curses.KEY_UP, "B": curses.KEY_DOWN,
                "H": curses.KEY_HOME, "F": curses.KEY_END,
                "5~": curses.KEY_PPAGE, "6~": curses.KEY_NPAGE,
                "1~": curses.KEY_HOME, "4~": curses.KEY_END,
                }.get(sequence[1:])

    def _frame(self, title, text, keys):
        """Draw the fixed parts; return the first line and the number of
        lines that are left for the content."""
        self.screen.erase()
        (height, width) = self.screen.getmaxyx()
        self._put(0, 0, (" htgettoken-doctor: " + title).ljust(width),
                  curses.A_REVERSE | curses.A_BOLD)
        y = 2
        for line in textwrap.wrap(text, max(width - 2, 20)):
            self._put(y, 1, line)
            y += 1
        self._put(height - 1, 0, (" " + keys).ljust(width), curses.A_REVERSE)
        return (y + 1, max(height - y - 3, 1))

    def busy(self, text):
        self._frame("working", text, "Ctrl-C quits")
        self.screen.refresh()

    def view(self, title, text, lines, keys="Enter continues"):
        """Show (level, line) pairs; level is ok, note, FAIL or None."""
        top = 0
        while True:
            (y, rows) = self._frame(title, text, keys +
                                    "   Up/Down scroll   Esc back")
            width = max(self.screen.getmaxyx()[1] - 2, 20)
            wrapped = []
            for (level, line) in lines:
                indent = " " * (7 if level else
                                len(line) - len(line.lstrip()) + 2)
                parts = textwrap.wrap(line, width, initial_indent=" " * 7
                                      if level else "",
                                      subsequent_indent=indent) or [""]
                wrapped += [(level if i == 0 else None, part)
                            for (i, part) in enumerate(parts)]
            top = max(0, min(top, len(wrapped) - rows))
            for (i, (level, line)) in enumerate(wrapped[top:top + rows]):
                self._put(y + i, 1, line)
                if level:
                    self._put(y + i, 1, "[%s]" % level.center(4),
                              self.colors.get(level, 0) | curses.A_BOLD)
            if top + rows < len(wrapped):
                self._put(y + rows, 1, "-- more --", curses.A_DIM)
            self.screen.refresh()
            key = self._key()
            if key == "\n":
                return
            top += {curses.KEY_UP: -1, curses.KEY_DOWN: 1,
                    curses.KEY_PPAGE: -rows, curses.KEY_NPAGE: rows}.get(key, 0)

    def checklist(self, title, text, items, selected, minimum=0, add=None):
        """Select any number of items, a list of (value, label) pairs where a
        value of None is a heading.  add, if given, is called with the UI and
        returns a new (value, label) item.  Returns the values in order."""
        items = list(items)
        selected = set(selected)
        keys = "Space select   * all/none   Enter accept   Esc back"
        if add:
            keys = "+ add   " + keys
        return self._list(title, text, items, selected, keys, minimum, add,
                          True)

    def choose(self, title, text, items, default=None):
        """Select exactly one of the (value, label) items."""
        return self._list(title, text, list(items), {default},
                          "Up/Down move   Enter choose   Esc back", 0, None,
                          False)

    def confirm(self, title, text, default=True):
        return self.choose(title, text, [(True, "Yes"), (False, "No")],
                           default)

    def _list(self, title, text, items, selected, keys, minimum, add, multiple):
        def usable():
            return [i for (i, item) in enumerate(items) if item[0] is not None]

        rowsof = usable()
        current = rowsof[0] if rowsof else 0
        if not multiple:
            for i in rowsof:
                if items[i][0] in selected:
                    current = i
        top = 0
        error = ""
        while True:
            (y, rows) = self._frame(title, text, keys)
            if current < top:
                top = current
            # show a heading together with its first item
            if top == current and top > 0 and items[top - 1][0] is None:
                top -= 1
            if current >= top + rows:
                top = current - rows + 1
            for (row, (value, label)) in enumerate(items[top:top + rows]):
                if value is None:
                    self._put(y + row, 1, label,
                              self.colors.get("head", 0) | curses.A_BOLD)
                    continue
                mark = ""
                if multiple:
                    mark = "[x] " if value in selected else "[ ] "
                attr = self.colors.get("ok", 0) \
                    if multiple and value in selected else 0
                if top + row == current:
                    attr = curses.A_REVERSE
                self._put(y + row, 2, mark + label, attr)
            below = len(items) - top - rows
            status = error
            if not status and below > 0:
                status = "-- %d more below --" % below
            self._put(y + rows, 1, status,
                      self.colors.get("FAIL", 0) if error else curses.A_DIM)
            self.screen.refresh()

            key = self._key()
            error = ""
            rowsof = usable()
            position = rowsof.index(current) if current in rowsof else 0
            if key == "\n":
                if not multiple:
                    return items[current][0]
                result = [items[i][0] for i in rowsof if items[i][0] in selected]
                if len(result) >= minimum:
                    return result
                error = "Select at least %d with the space bar" % minimum
            elif key == "+" and add:
                try:
                    item = add(self)
                except Back:
                    continue
                if item[0] not in [i[0] for i in items]:
                    items.append(item)
                selected.add(item[0])
                current = [i[0] for i in items].index(item[0])
            elif not rowsof:
                continue
            elif key == " " and multiple:
                selected ^= {items[current][0]}
            elif key == "*" and multiple:
                everything = set(items[i][0] for i in rowsof)
                selected = set() if everything <= selected else everything
            elif key in (curses.KEY_HOME, curses.KEY_END):
                current = rowsof[0 if key == curses.KEY_HOME else -1]
            elif key in (curses.KEY_UP, curses.KEY_DOWN, curses.KEY_PPAGE,
                         curses.KEY_NPAGE):
                step = {curses.KEY_UP: -1, curses.KEY_DOWN: 1,
                        curses.KEY_PPAGE: -rows, curses.KEY_NPAGE: rows}[key]
                current = rowsof[max(0, min(position + step, len(rowsof) - 1))]
            elif isinstance(key, str) and key.isalnum():
                # jump to the next item that starts with the letter
                for i in rowsof[position + 1:] + rowsof[:position + 1]:
                    if items[i][1].lower().startswith(key.lower()):
                        current = i
                        break

    def text(self, title, text, default="", check=None):
        """Ask for a line of text.  check(value) returns the result or
        raises ValueError with a message."""
        value = default or ""
        error = ""
        try:
            self._cursor(1)
            while True:
                (y, _) = self._frame(title, text,
                                     "Enter accept   Ctrl-U clear   Esc back")
                width = max(self.screen.getmaxyx()[1] - 4, 1)
                shown = value[-(width - 1):] if width > 1 else ""
                if error:
                    self._put(y + 2, 1, error, self.colors.get("FAIL", 0))
                self._put(y, 1, "> " + shown, curses.A_BOLD)
                self.screen.refresh()
                key = self._key()
                error = ""
                if key == "\n":
                    value = value.strip()
                    if check is None:
                        return value
                    try:
                        return check(value)
                    except ValueError as e:
                        error = str(e)
                elif key in (curses.KEY_BACKSPACE, "\x7f", "\b"):
                    value = value[:-1]
                elif key == "\x15":
                    value = ""
                elif isinstance(key, str) and key.isprintable():
                    value += key
        finally:
            self._cursor(0)
