"""JASS (Warcraft III's map script language) turned into Python, so a campaign map's own
war3map.j runs outside the game (see vgame.py).

    code = translate([common_j, blizzard_j, map_j])    -> Python source, native signatures

Functions that may wait (TriggerSleepAction, or anything that calls one) become generators
that yield the seconds to wait; all others are plain functions.
"""
import re

TOK = re.compile(r"""\s*(?:
    (?P<str>"(?:[^"\\]|\\.)*") | (?P<raw>'(?:[^'\\]|\\.)*') |
    (?P<num>0[xX][0-9a-fA-F]+|\$[0-9a-fA-F]+|\d+\.\d*|\.\d+|\d+) |
    (?P<name>[A-Za-z_]\w*) | (?P<op><=|>=|==|!=|[-+*/()\[\],<>=])
)""", re.X | re.S)
SLEEPERS = {"TriggerSleepAction", "TriggerWaitForSound", "TriggerExecuteWait"}
LEVEL = {"or": 1, "and": 2, "==": 4, "!=": 4, "<": 5, ">": 5, "<=": 5, ">=": 5, "+": 6, "-": 6, "*": 7, "/": 7}


def strip_comment(line):
    if "//" not in line:
        return line
    i, instr = 0, False
    while i < len(line):
        c = line[i]
        if instr:
            if c == "\\":
                i += 1
            elif c == '"':
                instr = False
        elif c == '"':
            instr = True
        elif c == "/" and line[i:i + 2] == "//":
            return line[:i]
        i += 1
    return line


def rawcode(s):
    n = 0
    for ch in s:
        n = n * 256 + (ord(ch) & 0xFF)
    return n


class Expr:
    """One expression, as Python text."""

    def __init__(self, text, sleepy):
        self.toks, pos = [], 0
        text = text.strip()
        while pos < len(text):
            m = TOK.match(text, pos)
            if not m:
                raise SyntaxError(f"expression {text[pos:pos + 40]!r}")
            self.toks.append((m.lastgroup, m.group(m.lastgroup)))
            pos = m.end()
        self.i, self.sleepy = 0, sleepy

    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def next(self):
        t = self.peek()
        self.i += 1
        return t

    def parse(self, low=0):
        left = self.unary()
        while True:
            k, v = self.peek()
            lv = LEVEL.get(v) if k in ("op", "name") else None
            if lv is None or lv <= low:
                return left
            self.next()
            right = self.parse(lv)
            if v == "/":
                left = f"_div({left},{right})"
            elif v == "+":
                left = f"_add({left},{right})"
            else:
                left = f"({left} {v} {right})"

    def unary(self):
        k, v = self.peek()
        if k == "name" and v == "not":
            self.next()
            return f"(not {self.parse(3)})"
        if k == "op" and v in "+-":
            self.next()
            return f"({v}{self.unary()})"
        return self.atom()

    def atom(self):
        k, v = self.next()
        if k == "str":
            return repr(re.sub(r"\\(.)", lambda m: {"n": "\n", "r": "\r", "t": "\t"}.get(m.group(1), m.group(1)), v[1:-1], flags=re.S))
        if k == "raw":
            return str(rawcode(v[1:-1].replace("\\\\", "\\")))
        if k == "num":
            if v[0] == "$":
                return str(int(v[1:], 16))
            if v[:2].lower() == "0x":
                return str(int(v, 16))
            if "." in v:
                return repr(float(v))
            return str(int(v, 8)) if len(v) > 1 and v[0] == "0" and all(c in "01234567" for c in v) else str(int(v))
        if k == "op" and v == "(":
            e = self.parse()
            self.next()
            return f"({e})"
        if k == "name":
            if v in ("true", "false", "null"):
                return {"true": "True", "false": "False", "null": "None"}[v]
            if v == "function":
                return "J" + self.next()[1]
            n = self.peek()[1]
            if n == "(":
                self.next()
                args = []
                while self.peek()[1] != ")":
                    args.append(self.parse())
                    if self.peek()[1] == ",":
                        self.next()
                self.next()
                call = f"J{v}({','.join(args)})"
                return f"(yield from {call})" if v in self.sleepy else call
            if n == "[":
                self.next()
                e = self.parse()
                self.next()
                return f"J{v}[{e}]"
            return "J" + v
        raise SyntaxError(f"token {v!r}")


DEFAULTS = {"integer": "0", "real": "0.0", "boolean": "False"}


def translate(sources, known=None):
    """(python source, natives {name: (types, return)}, globals {name: type}, sleepy names).
    known: what an earlier translate returned (common.j and Blizzard.j, done once)."""
    natives, gtypes, sleepy = ({}, {}, set(SLEEPERS)) if known is None else (
        dict(known[1]), dict(known[2]), set(known[3]))
    funcs, ginit = [], []
    for src in sources:
        mode, cur = None, None
        # A string may hold real line breaks: joined before the script is cut into lines.
        src = src.replace("\r\n", "\n").replace("\r", "\n")
        for line in src.split("\n"):
            line = strip_comment(line).strip()
            if not line:
                continue
            w = line.split(None, 1)[0]
            if mode == "globals":
                if w == "endglobals":
                    mode = None
                    continue
                m = re.match(r"(?:constant\s+)?(\w+)\s+(array\s+)?(\w+)\s*(?:=\s*(.*))?$", line)
                ty, arr, name, init = m.groups()
                gtypes[name] = ty
                ginit.append((name, ty, bool(arr), init))
            elif mode == "func":
                if w == "endfunction":
                    mode = None
                else:
                    cur[3].append(line)
            elif w == "globals":
                mode = "globals"
            elif w == "type":
                continue
            elif re.match(r"(constant\s+)?native\b", line):
                m = re.match(r"(?:constant\s+)?native\s+(\w+)\s+takes\s+(.*?)\s+returns\s+(\w+)", line)
                natives[m.group(1)] = (m.group(2), m.group(3))
            elif re.match(r"(constant\s+)?function\b", line):
                m = re.match(r"(?:constant\s+)?function\s+(\w+)\s+takes\s+(.*?)\s+returns\s+(\w+)", line)
                params = [] if m.group(2) == "nothing" else [p.split() for p in m.group(2).split(",")]
                cur = [m.group(1), params, m.group(3), []]
                funcs.append(cur)
                mode = "func"
    # Who may wait: closed over the calls.
    calls = {f[0]: set(re.findall(r"\b([A-Za-z]\w*)\s*\(", "\n".join(f[3]))) for f in funcs}
    grew = True
    while grew:
        grew = False
        for n, c in calls.items():
            if n not in sleepy and c & sleepy:
                sleepy.add(n)
                grew = True
    out = []
    for name, ty, arr, init in ginit:
        if arr:
            out.append(f"J{name}=Arr({DEFAULTS.get(ty, 'None')})")
        else:
            v = Expr(init, sleepy).parse() if init else DEFAULTS.get(ty, "None")
            out.append(f"J{name}={'float(' + v + ')' if ty == 'real' else v}")
    for f in funcs:
        out += _function(f, gtypes, sleepy)
    return "\n".join(out) + "\n", natives, gtypes, sleepy


def _function(f, gtypes, sleepy):
    name, params, ret, body = f
    ltypes = {p[1]: p[0] for p in params}
    used = set()
    lines, ind = [], 1

    def ex(t):
        return Expr(t, sleepy).parse()

    def emit(t):
        lines.append("\t" * ind + t)
    for ty, p in params:
        if ty == "real":
            emit(f"J{p}=float(J{p} or 0)")
    for line in body:
        line = re.sub(r"^debug\s+", "", line)
        w = re.match(r"\w+", line).group(0)
        rest = line[len(w):].strip()
        if w == "local":
            m = re.match(r"(\w+)\s+(array\s+)?(\w+)\s*(?:=\s*(.*))?$", rest, re.S)
            ty, arr, v, init = m.groups()
            ltypes[v] = ty
            if arr:
                emit(f"J{v}=Arr({DEFAULTS.get(ty, 'None')})")
            else:
                e = ex(init) if init else DEFAULTS.get(ty, "None")
                emit(f"J{v}={'float(' + e + ')' if ty == 'real' else e}")
        elif w == "set":
            m = re.match(r"(\w+)\s*(\[)?", rest)
            v = m.group(1)
            ty = ltypes.get(v) or gtypes.get(v)
            if v not in ltypes:
                used.add(v)
            if m.group(2):
                depth, i = 1, m.end()
                while depth:
                    depth += {"[": 1, "]": -1}.get(rest[i], 0)
                    i += 1
                idx, e = rest[m.end():i - 1], rest[i:].strip()[1:]
                e = ex(e)
                emit(f"J{v}[{ex(idx)}]={'float(' + e + ')' if ty == 'real' else e}")
            else:
                e = ex(rest[m.end():].strip()[1:])
                emit(f"J{v}={'float(' + e + ')' if ty == 'real' else e}")
        elif w == "call":
            emit(ex(rest))
        elif w == "return":
            e = ex(rest) if rest else ""
            emit(f"return {'float(' + e + ')' if e and ret == 'real' else e}")
        elif w in ("if", "elseif"):
            cond = ex(re.sub(r"\bthen\s*$", "", rest))
            if w == "elseif":
                emit("pass")
                ind -= 1
            emit(f"{'if' if w == 'if' else 'elif'} {cond}:")
            ind += 1
        elif w == "else":
            emit("pass")
            ind -= 1
            emit("else:")
            ind += 1
        elif w in ("endif", "endloop"):
            emit("pass")
            ind -= 1
        elif w == "loop":
            emit("while True:")
            ind += 1
            emit("_tick()")
        elif w == "exitwhen":
            emit(f"if {ex(rest)}: break")
        else:
            raise SyntaxError(line)
    head = [f"def J{name}({','.join('J' + p[1] for p in params)}):"]
    if used:
        head.append("\tglobal " + ",".join(sorted("J" + u for u in used)))
    if name in sleepy:
        head.append("\tif 0: yield")
    return head + lines + ["\tpass"]
