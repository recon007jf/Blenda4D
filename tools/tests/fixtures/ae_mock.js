// A stand-in for After Effects' scripting objects, so a script written by Export to After Effects can be run with
// Node and what it built can be checked without After Effects:
//     node ae_mock.js <script.jsx> <result.json>
// It knows only the calls the exported script may make, and it is strict: an unknown setting, a setting on the wrong
// kind of layer, or times and values of different lengths stop the run with an error, as After Effects would.
// It is a model written from After Effects' scripting guide, not After Effects: a pass here does not replace a run
// in the real program.
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const [, , jsxPath, outPath] = process.argv;
const alerts = [];
const project = { bitsPerChannel: 8, linearBlending: false, comps: [], folders: [], footage: [], undo: [] };
if (process.env.B4D_MOCK_BUSY) { project.folders.push({ typeName: "Folder", name: "Someone's own work" }); }   // a project already in use

const GROUPS = {
    "ADBE Transform Group": ["ADBE Position", "ADBE Orientation", "ADBE Scale", "ADBE Opacity", "ADBE Anchor Point"],
    "ADBE Light Options Group": ["ADBE Light Intensity", "ADBE Light Color", "ADBE Light Cone Angle", "ADBE Light Cone Feather 2"],
    "ADBE Camera Options Group": ["ADBE Camera Zoom"],
    "ADBE Effect Parade": [],
};
const SIZE = { "ADBE Position": 3, "ADBE Orientation": 3, "ADBE Scale": 3, "ADBE Light Color": 3 };

function check(name, v) {
    const n = SIZE[name] || 1;
    const ok = n === 1 ? typeof v === "number" && isFinite(v)
        : Array.isArray(v) && v.length === n && v.every((c) => typeof c === "number" && isFinite(c));
    if (!ok) { throw new Error(name + ": not a value of " + n + " number(s): " + JSON.stringify(v)); }
}

function Prop(name, layer) {
    this.matchName = name; this.layer = layer; this.value = null; this.keys = null; this.effects = [];
}
Prop.prototype.guard = function () {
    const L = this.layer;
    if (this.matchName === "ADBE Orientation" && L.kind === "light" && L.lightType === "POINT") {
        throw new Error("a point light has no Orientation");
    }
    if (this.matchName.indexOf("ADBE Light Cone") === 0 && L.lightType !== "SPOT") {
        throw new Error("only a spot light has a cone");
    }
};
Prop.prototype.setValue = function (v) { this.guard(); check(this.matchName, v); this.value = v; };
Prop.prototype.setValuesAtTimes = function (times, values) {
    this.guard();
    if (!Array.isArray(times) || !Array.isArray(values) || times.length !== values.length) {
        throw new Error(this.matchName + ": times and values differ in length");
    }
    for (let i = 0; i < values.length; i++) {
        check(this.matchName, values[i]);
        if (i && !(times[i] > times[i - 1])) { throw new Error(this.matchName + ": times not rising"); }
    }
    this.keys = { times: times.slice(), values: values.slice() };
};

function Group(name, layer) { this.matchName = name; this.layer = layer; this.props = {}; }
Group.prototype.property = function (name) {
    if (GROUPS[this.matchName].indexOf(name) < 0) { throw new Error(this.matchName + " has no " + name); }
    if (!this.props[name]) { this.props[name] = new Prop(name, this.layer); }
    return this.props[name];
};
Group.prototype.addProperty = function (name) {
    if (this.matchName !== "ADBE Effect Parade") { throw new Error("effects go in the Effects group"); }
    this.layer.effects.push(name);
    return {};
};

function Layer(kind, name, comp, source) {
    this.kind = kind; this.name = name; this.comp = comp; this.source = source || null;
    this.enabled = true; this.threeDLayer = kind === "light" || kind === "camera"; this.startTime = 0;
    this.blendingMode = "NORMAL"; this.autoOrient = "DEFAULT"; this.lightType = kind === "light" ? "POINT" : null;
    this.groups = {}; this.effects = [];
}
Layer.prototype.property = function (name) {
    const allowed = ["ADBE Transform Group"];
    if (this.kind === "light") { allowed.push("ADBE Light Options Group"); }
    if (this.kind === "camera") { allowed.push("ADBE Camera Options Group"); }
    if (this.kind === "av" || this.kind === "solid") { allowed.push("ADBE Effect Parade"); }
    if (allowed.indexOf(name) < 0) { throw new Error("a " + this.kind + " layer has no " + name); }
    if (!this.groups[name]) { this.groups[name] = new Group(name, this); }
    return this.groups[name];
};

function Comp(name, w, h, par, duration, fps) {
    const whole = (v) => typeof v === "number" && Math.floor(v) === v;
    if (typeof name !== "string" || !name) { throw new Error("addComp: name"); }
    if (!whole(w) || !whole(h) || w < 4 || h < 4 || w > 30000 || h > 30000) { throw new Error("addComp: size " + w + " x " + h); }
    if (!(par >= 0.01 && par <= 100)) { throw new Error("addComp: pixel aspect " + par); }
    if (!(duration > 0 && duration <= 10800)) { throw new Error("addComp: duration " + duration); }
    if (!(fps >= 1 && fps <= 999)) { throw new Error("addComp: frame rate " + fps); }
    Object.assign(this, { typeName: "Composition", name, width: w, height: h, pixelAspect: par, duration, frameRate: fps });
    this.displayStartTime = 0; this.displayStartFrame = 0; this.parentFolder = null; this.stack = []; this.opened = false;
    const comp = this;
    const add = (layer) => { comp.stack.unshift(layer); return layer; };          // a new layer goes on top
    this.layers = {
        add(item) {
            if (!item || (item.typeName !== "Footage" && item.typeName !== "Composition")) { throw new Error("layers.add: not footage or a composition"); }
            return add(new Layer("av", item.name, comp, item));
        },
        addNull(d) { if (!(d > 0)) { throw new Error("addNull: duration"); } return add(new Layer("null", "Null", comp)); },
        addSolid(color, n, sw, sh, sp, d) {
            if (!Array.isArray(color) || color.length !== 3) { throw new Error("addSolid: colour"); }
            if (!whole(sw) || !whole(sh) || sw < 1 || sh < 1 || sw > 30000 || sh > 30000) { throw new Error("addSolid: size"); }
            if (!(sp > 0) || !(d > 0)) { throw new Error("addSolid: pixel aspect or duration"); }
            const L = add(new Layer("solid", n, comp)); L.solid = { color, width: sw, height: sh }; return L;
        },
        addLight(n, c) { if (!Array.isArray(c) || c.length !== 2) { throw new Error("addLight: centre"); } return add(new Layer("light", n, comp)); },
        addCamera(n, c) { if (!Array.isArray(c) || c.length !== 2) { throw new Error("addCamera: centre"); } return add(new Layer("camera", n, comp)); },
    };
    this.openInViewer = function () { comp.opened = true; };
}

function FileObj(p) {
    if (!(this instanceof FileObj)) { return new FileObj(p); }
    this.fsName = path.resolve(String(p));
    this.exists = fs.existsSync(this.fsName);
    this.parent = { fsName: path.dirname(this.fsName) };
}
function ImportOptions(file) {
    if (!(file instanceof FileObj)) { throw new Error("ImportOptions: not a File"); }
    this.file = file; this.sequence = false; this.forceAlphabetical = false;
}

const app = {
    project: {
        get numItems() { return project.comps.length + project.folders.length + project.footage.length; },
        get linearBlending() { return project.linearBlending; },
        set linearBlending(v) { if (typeof v !== "boolean") { throw new Error("linearBlending"); } project.linearBlending = v; },
        get bitsPerChannel() { return project.bitsPerChannel; },
        set bitsPerChannel(v) { if ([8, 16, 32].indexOf(v) < 0) { throw new Error("bitsPerChannel"); } project.bitsPerChannel = v; },
        items: {
            addComp(...a) { const c = new Comp(...a); project.comps.push(c); return c; },
            addFolder(name) { const f = { typeName: "Folder", name }; project.folders.push(f); return f; },
        },
        importFile(io) {
            if (!(io instanceof ImportOptions) || !io.file.exists) { throw new Error("importFile: no such file"); }
            const ext = path.extname(io.file.fsName).toLowerCase();
            const item = {
                typeName: "Footage", name: path.basename(io.file.fsName), parentFolder: null, file: io.file.fsName,
                sequence: io.sequence, forceAlphabetical: io.forceAlphabetical,
                mainSource: { conformFrameRate: 0, hasAlpha: ext === ".png" || ext === ".exr", alphaMode: null, premulColor: null },
            };
            project.footage.push(item);
            return item;
        },
    },
    newProject() {},
    beginUndoGroup(n) { project.undo.push(n); },
    endUndoGroup() { project.undo.push(null); },
};

const sandbox = {
    app, File: FileObj, ImportOptions, $: { fileName: path.resolve(jsxPath) },
    alert: (m) => alerts.push(String(m)),
    BlendingMode: { NORMAL: "NORMAL", ADD: "ADD", MULTIPLY: "MULTIPLY" },
    AlphaMode: { STRAIGHT: "STRAIGHT", PREMULTIPLIED: "PREMULTIPLIED", IGNORE: "IGNORE" },
    LightType: { POINT: "POINT", SPOT: "SPOT", PARALLEL: "PARALLEL", AMBIENT: "AMBIENT" },
    AutoOrientType: { NO_AUTO_ORIENT: "NO_AUTO_ORIENT" },
};

let error = null;
try {
    vm.runInNewContext(fs.readFileSync(jsxPath, "utf8"), sandbox, { filename: jsxPath });
} catch (e) {
    error = String(e && e.stack ? e.stack : e);
}

function track(p) {
    if (!p) { return null; }
    return p.keys ? { keys: p.keys.values.length, first: p.keys.values[0], last: p.keys.values[p.keys.values.length - 1], values: p.keys.values }
        : { value: p.value };
}
function layerOut(L) {
    const t = (L.groups["ADBE Transform Group"] || { props: {} }).props;
    const lo = (L.groups["ADBE Light Options Group"] || { props: {} }).props;
    const co = (L.groups["ADBE Camera Options Group"] || { props: {} }).props;
    return {
        kind: L.kind, name: L.name, enabled: L.enabled, threeD: L.threeDLayer, startTime: L.startTime,
        blendingMode: L.blendingMode, autoOrient: L.autoOrient, lightType: L.lightType, effects: L.effects,
        source: L.source ? L.source.name : null, solid: L.solid || null,
        position: track(t["ADBE Position"]), orientation: track(t["ADBE Orientation"]), scale: track(t["ADBE Scale"]),
        intensity: track(lo["ADBE Light Intensity"]), color: track(lo["ADBE Light Color"]),
        cone: track(lo["ADBE Light Cone Angle"]), feather: track(lo["ADBE Light Cone Feather 2"]),
        zoom: track(co["ADBE Camera Zoom"]),
    };
}
const result = {
    error, alerts, bitsPerChannel: project.bitsPerChannel, linearBlending: project.linearBlending, undo: project.undo,
    folders: project.folders.map((f) => f.name),
    footage: project.footage.map((f) => ({
        name: f.name, file: f.file, sequence: f.sequence, forceAlphabetical: f.forceAlphabetical,
        fps: f.mainSource.conformFrameRate, alphaMode: f.mainSource.alphaMode, folder: f.parentFolder ? f.parentFolder.name : null,
    })),
    comps: project.comps.map((c) => ({
        name: c.name, width: c.width, height: c.height, pixelAspect: c.pixelAspect, duration: c.duration,
        frameRate: c.frameRate, displayStartTime: c.displayStartTime, displayStartFrame: c.displayStartFrame, opened: c.opened,
        folder: c.parentFolder ? c.parentFolder.name : null,
        layers: c.stack.map(layerOut),                      // top of the stack first, as After Effects lists them
    })),
};
fs.writeFileSync(outPath, JSON.stringify(result));
process.exit(error ? 1 : 0);
