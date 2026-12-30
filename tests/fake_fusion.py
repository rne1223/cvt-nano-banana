"""A small stand-in for Fusion: enough of a comp to run every job without Resolve or a request to Google.

Rendering is real: a Saver writes a PNG of what its input chain makes, so masks and crops are tested on
pixels. Pictures are made of flat rectangles, so most rows are the same and only made once."""
import struct
import zlib

WHITE = (255, 255, 255, 255)


def png(width, height, rows, alpha=False):
    channels = 4 if alpha else 3
    packed = {}
    raw = bytearray()
    for row in rows:
        if id(row) not in packed:
            packed[id(row)] = b"\0" + bytes(v for pixel in row for v in pixel[:channels])
        raw += packed[id(row)]

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6 if alpha else 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 1)) + chunk(b"IEND", b""))


def flat_png(width, height, color=(90, 90, 90, 255), alpha=False):
    row = [color] * width
    return png(width, height, [row] * height, alpha)


class Image(object):
    def __init__(self, size):
        self.Width, self.Height = size


class Output(object):
    def __init__(self, tool):
        self.tool = tool

    def GetTool(self):
        return self.tool

    def GetValue(self, frame):
        return Image(self.tool.size())


class Input(object):
    def __init__(self, tool, name):
        self.tool, self.name = tool, name

    def GetConnectedOutput(self):
        source = self.tool.wires.get(self.name)
        return Output(source) if source is not None else None


class Tool(object):
    """`picture` is (width, height, base color, [(x0, y0, x1, y1, color)]) for a tool that makes one."""

    def __init__(self, comp, kind, name, x=0, y=0, picture=None):
        self.comp, self.kind, self.Name, self.pos = comp, kind, name, (x, y)
        self.picture, self.inputs, self.wires, self.data, self.children = picture, {}, {}, {}, []
        self.pass_through = False

    @property
    def Input(self):
        return Input(self, "Input")

    def SetAttrs(self, attrs):
        if "TOOLS_Name" in attrs:
            wanted, name, n = attrs["TOOLS_Name"], attrs["TOOLS_Name"], 1
            while any(t.Name == name for t in self.comp.tools if t is not self):
                name, n = "%s_%d" % (wanted, n), n + 1
            self.Name = name
        if "TOOLB_PassThrough" in attrs:
            self.pass_through = attrs["TOOLB_PassThrough"]

    def GetAttrs(self, key=None):
        attrs = {"TOOLS_RegID": self.kind, "TOOLB_PassThrough": self.pass_through, "TOOLS_Name": self.Name}
        return attrs if key is None else attrs.get(key)

    def SetInput(self, name, value, frame=None):
        self.inputs[name] = value

    def GetInput(self, name, frame=None):
        return self.inputs.get(name)

    def GetInputList(self):
        return {}

    def ConnectInput(self, name, source):
        self.wires[name] = source.tool if isinstance(source, Output) else source

    def FindMainOutput(self, n):
        return Output(self)

    def GetChildrenList(self):
        return dict(enumerate(self.children, 1))

    def GetData(self, key):
        return self.data.get(key)

    def SetData(self, key, value):
        self.data[key] = value

    def Delete(self):
        self.comp.tools.remove(self)

    def size(self):
        if self.picture:
            return self.picture[:2]
        if self.kind == "Crop":
            return self.inputs["XSize"], self.inputs["YSize"]
        if self.kind in ("BetterResize", "Background"):
            return self.inputs["Width"], self.inputs["Height"]
        return (self.wires.get("Input") or self.wires["Background"]).size()

    def rows(self):
        width, height = self.size()
        made = {}

        def once(key, make):
            if key not in made:
                made[key] = make()
            return made[key]

        if self.picture:
            base, boxes = self.picture[2], self.picture[3]

            def paint(y):
                row = [base] * width
                for x0, y0, x1, y1, color in boxes:
                    if y0 <= y < y1:
                        row[x0:x1] = [color] * (x1 - x0)
                return row
            return [once(tuple(b[1] <= y < b[3] for b in boxes), lambda: paint(y)) for y in range(height)]
        if self.kind == "Background":
            mask = self.wires["EffectMask"].rows()
            return [once(id(r), lambda: [(p[3],) * 4 for p in r]) for r in mask]
        if self.kind == "ChannelBoolean":
            pick = [self.inputs[c] for c in ("ToRed", "ToGreen", "ToBlue", "ToAlpha")]
            index = {5: 0, 6: 1, 7: 2, 8: 3}
            source = self.wires["Background"].rows()
            return [once(id(r), lambda: [tuple(255 if c == 16 else p[index[c]] for c in pick) for p in r])
                    for r in source]
        source = self.wires["Input"].rows()
        if self.kind == "BetterResize":
            sw, sh = len(source[0]), len(source)
            picked = [source[y * sh // height] for y in range(height)]
            return [once(id(r), lambda: [r[x * sw // width] for x in range(width)]) for r in picked]
        if self.kind == "Crop":  # offsets count from the bottom
            x, top = self.inputs["XOffset"], len(source) - (self.inputs["YOffset"] + height)
            return [once(id(r), lambda: r[x:x + width]) for r in source[top:top + height]]
        raise AssertionError("the fake cannot render a %s" % self.kind)


class Flow(object):
    def __init__(self, comp):
        self.comp = comp

    def Select(self, *args):
        self.comp.selected = []

    def SetPos(self, tool, x, y):
        tool.pos = (x, y)

    def GetPosTable(self, tool):
        return {1: tool.pos[0], 2: tool.pos[1]}


class Comp(object):
    def __init__(self, folder, size=(800, 600)):
        self.folder, self.size, self.tools, self.selected = folder, size, [], []
        self.ActiveTool, self.CurrentTime, self.locks, self.undo, self.data = None, 1045.0, 0, 0, {}
        self.attrs = {"COMPS_Name": "sh010_v003.comp", "COMPS_FileName": "sh010_v003.comp",
                      "COMPN_RenderStart": 1001, "COMPN_RenderEnd": 1100,
                      "COMPN_GlobalStart": 1001, "COMPN_GlobalEnd": 1100}
        self.CurrentFrame = type("Frame", (), {})()
        self.CurrentFrame.FlowView = Flow(self)

    def add(self, kind, name, x=0, y=0, picture=None):
        tool = Tool(self, kind, name, x, y, picture)
        self.tools.append(tool)
        return tool

    def select(self, *tools):
        self.selected, self.ActiveTool = list(tools), tools[0] if tools else None

    def AddTool(self, kind, x, y):
        assert not self.selected, "a tool was added with something selected: Fusion would wire it in"
        n = 1
        while any(t.Name == "%s%d" % (kind, n) for t in self.tools):
            n += 1
        return self.add(kind, "%s%d" % (kind, n), x, y)

    def FindTool(self, name):
        return next((t for t in self.tools if t.Name == name), None)

    def GetToolList(self, selected=False, kind=None):
        tools = self.selected if selected else self.tools
        return dict(enumerate((t for t in tools if kind is None or t.kind == kind), 1))

    def SetActiveTool(self, tool=None):
        self.ActiveTool = tool

    def GetAttrs(self, key=None):
        return dict(self.attrs) if key is None else self.attrs.get(key)

    def SetAttrs(self, attrs):
        self.attrs.update(attrs)

    def GetPrefs(self, name):
        return self.size[0] if name.endswith("Width") else self.size[1]

    def GetData(self, key):
        return self.data.get(key)

    def SetData(self, key, value):
        self.data[key] = value

    def MapPath(self, text):
        for start in ("ProjectMedia:/", "comp:/"):
            if text.startswith(start):
                return self.folder + "/" + text[len(start):]
        return text

    def ReverseMapPath(self, path):
        return path

    def Lock(self):
        self.locks += 1

    def Unlock(self):
        self.locks -= 1

    def StartUndo(self, name):
        self.undo += 1

    def EndUndo(self, keep):
        self.undo -= 1

    def Render(self, settings):
        self.attrs["COMPN_RenderStart"] = self.attrs["COMPN_RenderEnd"] = settings["Start"]
        for saver in self.tools:
            if saver.kind != "Saver" or saver.pass_through:
                continue
            stem, ext = saver.inputs["Clip"].rsplit(".", 1)
            source = saver.wires["Input"]
            data = png(*source.size(), source.rows())
            if ext == "jpg":
                data = b"\xff\xd8 not a real JPEG " + data
            with open("%s%04d.%s" % (stem, settings["Start"], ext), "wb") as f:
                f.write(data)


class Fusion(object):
    def __init__(self, comp, resolve=None):
        self.comp, self.resolve = comp, resolve

    def GetResolve(self):
        return self.resolve

    def GetCurrentComp(self):
        return self.comp

    def Wait(self, seconds):
        pass


class Folder(object):
    def __init__(self, name):
        self.name, self.folders, self.clips = name, [], []

    def GetName(self):
        return self.name

    def GetSubFolderList(self):
        return self.folders

    def GetClipList(self):
        return self.clips


class Clip(object):
    def __init__(self, path):
        self.properties = {"File Path": path}

    def GetClipProperty(self, name):
        return self.properties.get(name)

    def SetClipProperty(self, name, value):
        self.properties[name] = value
        return True


class Resolve(object):
    """The app, project manager, project, media pool, timeline and clip in one: only names matter here."""

    def __init__(self, name="NYC", clip="sh010.mov", color="aces"):
        self.name, self.clip, self.color = name, clip, color
        self.root = Folder("Master")
        self.root.folders.append(Folder("05 FINISHING"))
        self.current = self.root

    def _self(self):
        return self

    GetProjectManager = GetCurrentProject = GetMediaPool = GetCurrentTimeline = _self

    def GetCurrentVideoItem(self):
        return type("Item", (), {"GetName": lambda item: self.clip})()

    def GetName(self):
        return self.name

    def GetSetting(self, name):
        return self.color

    def GetRootFolder(self):
        return self.root

    def GetCurrentFolder(self):
        return self.current

    def SetCurrentFolder(self, folder):
        self.current = folder

    def AddSubFolder(self, parent, name):
        parent.folders.append(Folder(name))
        return parent.folders[-1]

    def ImportMedia(self, paths):
        self.current.clips += [Clip(p) for p in paths]
        return self.current.clips[-len(paths):]
