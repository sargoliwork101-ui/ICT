# -*- coding: utf-8 -*-
"""موتور چیدمان واقعی Tk برای تست بدون نمایشگر.

چرا این ماژول وجود دارد؟
------------------------
`tk_stubs.py` فقط `pack()` را ذخیره می‌کند و `pack_propagate()` را نادیده
می‌گیرد. یعنی هر تستی که روی آن نوشته شود **نمی‌تواند** باگ هندسی بگیرد.

نمونهٔ واقعی: v1.31.9 روی یک فریم `pack_propagate(False)` گذاشت بدون اینکه
اندازهٔ صریح بدهد. در Tk واقعی آن فریم ۱×۱ پیکسل شد و بوم ۳۰۰×۳۰۰ داخلش
ناپدید شد. در stub، `winfo_width()` همیشه ۱۱۰۰ برمی‌گرداند، پس همهٔ تست‌ها
سبز ماندند و باگ به دست کاربر رسید.

این ماژول الگوریتم واقعی pack تی‌کی را پیاده می‌کند:
اندازهٔ درخواستی = اندازهٔ منجمدشده، سپس اندازهٔ صریح، سپس مجموع فرزندان.

استفاده:
    win = Node("win", width=None)
    body = Node("body", win, width=360, height=300)
    body.pack(padx=14, pady=4)
    body.pack_propagate(False)
    canvas = Node("canvas", body, width=360, height=300)
    canvas.pack()
    layout(win, 420, 600)
    find(win, "canvas").w   # اندازهٔ واقعی
"""

DEFAULT_W = 1
DEFAULT_H = 1


class Node:
    """یک ویجت در درخت چیدمان."""

    def __init__(self, name, parent=None, width=None, height=None):
        self.name = name
        self.parent = parent
        self.children = []
        self.explicit_w = width      # اندازهٔ صریح (width= در سازنده)
        self.explicit_h = height
        self.pack_opts = None        # None = چیده نشده
        self.pinned_w = None         # منجمدشده با pack_propagate(False)
        self.pinned_h = None
        self.x = self.y = 0
        self.w = self.h = 0
        if parent is not None:
            parent.children.append(self)

    # ---------------------------------------------------------------- pack
    def pack(self, side="top", fill="none", expand=False,
             padx=0, pady=0, anchor="center", **kw):
        def _sum(v):
            # Tk اجازه می‌دهد padx=(a, b) یا pady=(a, b) بدهیم
            return sum(v) if isinstance(v, (tuple, list)) else v
        self.pack_opts = {"side": side, "fill": fill, "expand": bool(expand),
                          "padx": _sum(padx), "pady": _sum(pady), "anchor": anchor}
        return self

    def pack_propagate(self, flag):
        """Tk: اندازهٔ فریم از این پس از فرزندانش پیروی نمی‌کند.

        اگر اندازهٔ صریح داده شده، همان می‌ماند (کد درست v1.31.10).
        اگر نداده باشد، اندازهٔ *لحظهٔ فراخوانی* منجمد می‌شود؛ چون فرزندی هنوز
        چیده نشده این اندازه ۱×۱ است — همان باگ v1.31.9.
        """
        if not flag:
            self.pinned_w = (int(self.explicit_w) if self.explicit_w is not None
                             else self._children_extent("w"))
            self.pinned_h = (int(self.explicit_h) if self.explicit_h is not None
                             else self._children_extent("h"))
        return self

    def _children_extent(self, axis):
        packed = [c for c in self.children if c.pack_opts is not None]
        if not packed:
            return DEFAULT_W if axis == "w" else DEFAULT_H
        if axis == "w":
            horiz = sum(c.reqwidth() + 2 * c.pack_opts["padx"]
                        for c in packed if c.pack_opts["side"] in ("left", "right"))
            vert = max([c.reqwidth() + 2 * c.pack_opts["padx"]
                        for c in packed if c.pack_opts["side"] in ("top", "bottom")] or [0])
            return max(1, horiz, vert)
        vert = sum(c.reqheight() + 2 * c.pack_opts["pady"]
                   for c in packed if c.pack_opts["side"] in ("top", "bottom"))
        horiz = max([c.reqheight() + 2 * c.pack_opts["pady"]
                     for c in packed if c.pack_opts["side"] in ("left", "right")] or [0])
        return max(1, vert, horiz)

    # ------------------------------------------------------------ reqsize
    def reqwidth(self):
        """عرض درخواستی: منجمدشده ← صریح ← مجموع فرزندان."""
        if self.pinned_w is not None:
            return int(self.pinned_w)
        if self.explicit_w is not None:
            return int(self.explicit_w)
        return self._children_extent("w")

    def reqheight(self):
        """ارتفاع درخواستی: منجمدشده ← صریح ← مجموع فرزندان."""
        if self.pinned_h is not None:
            return int(self.pinned_h)
        if self.explicit_h is not None:
            return int(self.explicit_h)
        return self._children_extent("h")


def _fill_size(node, cavity_w, cavity_h, opts):
    """اندازهٔ نهایی اسلیو داخل حفره‌اش."""
    rw, rh = node.reqwidth(), node.reqheight()
    w = cavity_w if opts["fill"] in ("x", "both") else min(rw, cavity_w)
    h = cavity_h if opts["fill"] in ("y", "both") else min(rh, cavity_h)
    return max(0, w), max(0, h)


def solve(node, avail_w, avail_h):
    """حفرهٔ node را بین فرزندانش پخش می‌کند (الگوریتم pack).

    هر اسلیو از یک لبه فضای خودش را می‌گیرد و حفره کوچک می‌شود؛ سپس هر فرزند
    داخل اندازهٔ خودش بازگشتی حل می‌شود. این ترتیب دقیقاً همان چیزی است که
    باعث می‌شود یک فریم ۱×۱ فرزند ۳۶۰×۳۰۰ را بگیرد و صفر به آن بدهد.
    """
    node.w, node.h = max(0, avail_w), max(0, avail_h)

    packed = [c for c in node.children if c.pack_opts is not None]
    if not packed:
        return node

    cav_x = cav_y = 0
    cav_w, cav_h = node.w, node.h

    # ---- مرحلهٔ ۱: هر اسلیو سهم خودش را از حفره می‌گیرد ----
    for c in packed:
        o = c.pack_opts
        px, py = 2 * o["padx"], 2 * o["pady"]
        side = o["side"]

        if side in ("top", "bottom"):
            need = min(c.reqheight() + py, cav_h)
            w, h = _fill_size(c, max(0, cav_w - px), max(0, need - py), o)
            if side == "top":
                c.x, c.y = cav_x + o["padx"], cav_y + o["pady"]
                cav_y += h + py
                cav_h = max(0, cav_h - h - py)
            else:
                c.x = cav_x + o["padx"]
                c.y = cav_y + cav_h - h - o["pady"]
                cav_h = max(0, cav_h - h - py)
            c.w, c.h = w, h
        else:
            need = min(c.reqwidth() + px, cav_w)
            w, h = _fill_size(c, max(0, need - px), max(0, cav_h - py), o)
            if side == "left":
                c.x, c.y = cav_x + o["padx"], cav_y + o["pady"]
                cav_x += w + px
                cav_w = max(0, cav_w - w - px)
            else:
                c.x = cav_x + cav_w - w - o["padx"]
                c.y = cav_y + o["pady"]
                cav_w = max(0, cav_w - w - px)
            c.w, c.h = w, h

        # فرزند داخل اندازهٔ خودش حل می‌شود (حتی اگر صفر باشد)
        solve(c, c.w, c.h)

    # ---- مرحلهٔ ۲: expand فضا را پخش می‌کند ----
    expanders = [c for c in packed if c.pack_opts["expand"]]
    if expanders and (cav_w > 0 or cav_h > 0):
        n = len(expanders)
        vert = [c for c in expanders if c.pack_opts["side"] in ("top", "bottom")]
        horiz = [c for c in expanders if c.pack_opts["side"] in ("left", "right")]
        if vert:
            extra = cav_h // len(vert)
            for c in vert:
                c.h += extra
                if c.pack_opts["fill"] in ("x", "both"):
                    c.w = cav_w
                solve(c, c.w, c.h)
        if horiz:
            extra = cav_w // len(horiz)
            for c in horiz:
                c.w += extra
                if c.pack_opts["fill"] in ("y", "both"):
                    c.h = cav_h
                solve(c, c.w, c.h)
    return node


def layout(root, width, height):
    """درخت را با اندازهٔ پنجره حل می‌کند."""
    return solve(root, width, height)


def walk(node):
    yield node
    for c in node.children:
        yield from walk(c)


def find(root, name):
    for n in walk(root):
        if n.name == name:
            return n
    return None


def visible_area(node, container_w, container_h):
    """چقدر از این ویجت واقعاً دیده می‌شود (px²) — کلید تشخیص ناپدیدشدن."""
    x1, y1 = max(0, node.x), max(0, node.y)
    x2, y2 = min(container_w, node.x + node.w), min(container_h, node.y + node.h)
    if x2 <= x1 or y2 <= y1:
        return 0
    return (x2 - x1) * (y2 - y1)
