"use strict";

// Match the normalized locations used by eyegaze/fit.py.
const stages = {
  fit: {
    points: [[0,0],[.5,0],[1,0],[.25,.25],[.75,.25],[0,.5],[.5,.5],[1,.5],[.25,.75],[.75,.75],[0,1],[.5,1],[1,1]],
    text: "Look at the targets in order. Each one gives the model a known location to associate with a stable pupil position."
  },
  check: {
    points: [[.39,.46],[.81,.16],[.19,.84],[.83,.78],[.17,.15]],
    text: "Five unseen positions test accuracy. Studio checks both median and worst error before allowing pointer control. A pass can still miss small buttons."
  },
  align: {
    points: [[.15,.22],[.85,.22],[.5,.82]],
    text: "After moving your chair, three known fixations estimate a new eye position. Studio keeps that change only after another five-point check. If the frame slipped, repeat training."
  }
};
const get = id => document.getElementById(id);
const board = get("board");
let points, active;
function selectPoint(index) {
  active = (index + points.length) % points.length;
  const [x, y] = points[active];
  Array.from(board.children).forEach((dot, i) => dot.setAttribute("aria-pressed", String(i === active)));
  get("count").textContent = "Target " + String(active + 1).padStart(2, "0") + " / " + points.length;
  get("position").textContent = "X " + x.toFixed(2) + "   Y " + y.toFixed(2);
}
function showStage(stage) {
  document.querySelectorAll("[data-stage]").forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.stage === stage));
  });
  points = stages[stage].points;
  get("explain").textContent = stages[stage].text;
  board.replaceChildren();
  points.forEach(([x,y], i) => {
    const dot = document.createElement("button");
    dot.style.left = x * 100 + "%";
    dot.style.top = y * 100 + "%";
    dot.setAttribute("aria-label", "Target " + (i+1) + ", x " + x + ", y " + y);
    dot.addEventListener("click", () => selectPoint(i));
    board.append(dot);
  });
  selectPoint(0);
}
document.querySelectorAll("[data-stage]").forEach(button => {
  button.addEventListener("click", () => showStage(button.dataset.stage));
});
get("prev").onclick = () => selectPoint(active - 1);
get("next").onclick = () => selectPoint(active + 1);
get("count").parentElement.setAttribute("aria-live", "polite");
showStage("fit");

const port = get("port");
function updatePort() {
  const name = port.value.trim().toUpperCase();
  const ok = /^COM[1-9][0-9]{0,3}$/.test(name);
  get("commands").hidden = !ok;
  get("status").textContent = ok ? "Confirm " + name + " belongs to the ESP32 before running the upload." :
    name ? "Enter COM followed by your port number." : "Use the port that appeared in step 2.";
  const pio = ".\\.venv\\Scripts\\pio.exe ";
  get("upload").textContent = ok ? pio + "run -d firmware -e esp32dev -t upload --upload-port " + name : "";
  get("monitor").textContent = ok ? pio + "device monitor --port " + name + " --baud 115200" : "";
}
port.addEventListener("input", updatePort);
updatePort();
if (navigator.clipboard && navigator.clipboard.writeText) {
  document.querySelectorAll("pre").forEach(pre => {
    const copy = document.createElement("button");
    copy.textContent = "Copy";
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(pre.querySelector("code").textContent);
        copy.textContent = "Copied";
      } catch {
        copy.textContent = "Select manually";
      }
      setTimeout(() => copy.textContent = "Copy", 1800);
    };
    pre.append(copy);
  });
}
