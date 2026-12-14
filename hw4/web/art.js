// Local line drawings. The illustration has no external assets or animation.
const icons = {
  plus: "M12 4v16M4 12h16",
  exit: "M10 3H4v18h6M9 12h12m-5-5 5 5-5 5",
  chat: "M20 11a8.8 8 0 0 1-11.8 7.6L3 21l1.6-5A8.8 8 0 1 1 20 11ZM7.5 10h8m-8 3h5",
  key: "M9.5 11.5a6 6 0 1 1 3 3L10 17H7v3H3v-3ZM16 7h.5",
  arrow: "M3 12h17m-6-6 6 6-6 6",
  back: "M21 12H4m6 6-6-6 6-6",
  lock: "M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3m-4 5v2",
  send: "M2.5 10 21 3l-6 18-4-8-8.5-3ZM11 13 21 3",
  quill: "M3 22 16 8M6 18Q4 6 21 2L19 9l-5 2h4q-3 6-12 7Z",
  save: "M6 3h12v18l-6-4-6 4Z",
  book: "M12 6q-4-3-10-2v15q6-1 10 2 4-3 10-2V4q-6-1-10 2Zm0 0v15",
  refresh: "M21 4v6h-6m-12 10v-6h6M4 9a8.4 8.4 0 0 1 16-1l1 2M3 14l1 2a8.4 8.4 0 0 0 16-1",
  books: "M3 15q-2 0-2 3t2 3h17q-1-3 0-6H3Zm2-6h16q-1 3 0 6H5a3 3 0 0 1 0-6ZM5 9 18 3q2-1 3 1t-1 4l-2 1M7 8 5 4 16 1l2 2M12 12h7M5 18h8M6 15v5m2-5v5M6 9v5m2-5v5"
};

for (const element of document.querySelectorAll("[data-icon]")) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 96;
  element.setAttribute("aria-hidden", "true");
  const pen = canvas.getContext("2d");
  pen.scale(4, 4);
  pen.strokeStyle = getComputedStyle(element).color;
  pen.lineWidth = element.dataset.icon === "books" ? .75 : 1.75;
  pen.lineJoin = pen.lineCap = "round";
  pen.stroke(new Path2D(icons[element.dataset.icon]));
  element.append(canvas);
}

function compass(ctx) {
  ctx.translate(50, 50);
  ctx.strokeStyle = "#eaca85";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(0, 0, 34, 0, Math.PI * 2);
  ctx.stroke();
  for (let i = 0; i < 8; i++) {
    const radius = i % 2 ? 32 : 49;
    ctx.fillStyle = i % 2 ? "#bd914a" : "#ffdf94";
    ctx.fill(new Path2D(`M0 0V-${radius}L8 -8Z`));
    ctx.stroke(new Path2D(`M0 0V-${radius}L-8 -8Z`));
    ctx.rotate(Math.PI / 4);
  }
  ctx.fillStyle = "#153e34";
  ctx.beginPath();
  ctx.arc(0, 0, 7, 0, Math.PI * 2);
  ctx.fill();
  ctx.stroke();
}

function valley(ctx) {
  ctx.scale(2, 2);
  let seed = 617;
  function random() {
    seed = seed * 16807 % 2147483647;
    return seed / 2147483647;
  }
  function ink(color, path) {
    ctx.fillStyle = color;
    ctx.fill(new Path2D(path));
  }
  function stroke(color, path, width = 1) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.stroke(new Path2D(path));
  }

  const sky = ctx.createRadialGradient(280, 104, 26, 280, 104, 140);
  sky.addColorStop(0, "#f9e6b7");
  sky.addColorStop(1, "#fffaef00");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, 700, 200);
  ink("#ebbe74", "M250 84a31 31 0 1 0 62 0a31 31 0 1 0-62 0");
  for (let i = 0; i < 52; i++) {
    const x = 80 + random() * 500, y = 42 + random() * 77;
    stroke("#fffaf0bf", `M${x} ${y}q24 -3 65 0`, random() * 3);
  }

  // Trace broken ridgelines and hatch the shaded slopes.
  function ridge(points, color, shadow) {
    let path = "M0 245";
    let lines = "";
    for (let i = 1; i < points.length; i++) {
      const [a, b] = points[i - 1], [end, top] = points[i];
      let noise = 0;
      for (let x = a; x < end; x += 1.4) {
        noise = noise * .83 + (random() - .5) * 5;
        const y = b + (x - a) * (top - b) / (end - a) + noise;
        path += `L${x} ${y}`;
        const length = random() * (top > b ? 39 : 10);
        lines += `M${x} ${y}l${-length * .6} ${length}`;
      }
    }
    ink(color, path + "L700 245Z");
    stroke(shadow, path + lines, .8);
  }
  ridge([[0,155],[118,94],[149,108],[240,67],[268,102],[298,91],[348,128],
         [377,95],[391,98],[423,60],[490,116],[570,84],[700,142]], "#e6ddc4", "#c7b993");
  ridge([[0,150],[87,119],[119,84],[138,89],[186,37],[208,72],[221,69],[268,123],
         [283,112],[334,147],[397,113],[431,126],[554,98],[610,70],[700,132]], "#b7bfaa", "#788f80");
  ink("#fff7e0", "M142 86l44-49 20 33-18-15 1 11-9-6-24 27 11-21ZM400 90l23-30 15 13-16-5Z");
  ridge([[0,128],[90,107],[155,140],[185,133],[237,153],[269,142],[328,161],
         [399,145],[492,115],[565,147],[620,108],[700,125]], "#879e8c", "#627f70");

  const dark = "#324f46";
  function tower(x, y, width, height) {
    const roof = width * 1.65;
    ctx.fillStyle = "#e1cea1";
    ctx.fillRect(x - width / 2, y, width, height);
    ctx.fillStyle = dark;
    ctx.fillRect(x, y, width / 2, height);
    ctx.fillRect(x - width / 2, y, 1, height);
    for (let i = 4; i < height; i += 10) ctx.fillRect(x - width / 4, y + i, 1.6, 5);
    ink(dark, `M${x} ${y - roof}l${width * .68} ${roof}h-${width * 1.36}Z`);
    stroke(dark, `M${x} ${y - roof}v-9`);
  }
  tower(506, 89, 12, 50);
  tower(465, 79, 12, 62);
  tower(483, 58, 17, 80);
  ink("#b46738", "M483 20q9 4 18 0l-7 5 6 2q-11 3-17 0Z");
  ink(dark, "M444 139V107l14-13h35l8 11h19v34Z");
  tower(450, 100, 10, 40);
  tower(493, 88, 14, 47);
  tower(521, 109, 9, 32);
  for (let i = 0; i < 8; i++) {
    const x = 310 + random() * 72, y = 32 + random() * 40;
    stroke(dark, `M${x} ${y}q4 -1 6 3q2 -5 7 -5`, 1.15);
  }
  ridge([[0,151],[87,127],[171,165],[201,156],[299,184],[366,168],[419,143],[435,142],
         [463,120],[517,134],[570,160],[628,131],[700,158]], "#587967", "#345b50");
  ink("#dbd3aa", "M75 189Q227 174 340 180L660 158V245H65Z");
  ink("#fff6d9", "M341 179Q469 179 334 196T443 245H322Q215 208 321 193T341 179");
  for (let i = 0; i < 170; i++) {
    stroke("#98884f68", `M${140 + random() * 420} ${181 + random() * 61}h${random() * 30}`);
  }
  function pine(x, y, h, color) {
    ctx.fillStyle = color;
    ctx.fillRect(x, y - h, h / 70, h);
    for (let i = 1; i < 14; i++) {
      const t = i / 16;
      const w = h * t * (.1 + random() * .16);
      ink(color, `M${x} ${y - h + h * t - h * .09}l${w} ${h * .18}l-${w} -${h * .05}l-${w} ${h * .07}Z`);
    }
  }
  for (const side of [1, -1]) {
    ctx.save();
    if (side === -1) { ctx.translate(700, 9); ctx.scale(-1, 1); }
    for (const [level, color] of ["#507568", "#30564c", "#173f37"].entries()) {
      const y = 135 + level * 26;
      ink(color, `M0 ${y}Q135 ${y + 19} 301 ${y + 73}l-90 7 131 61H0Z`);
      for (let x = 0; x < 300; x += 4 + random() * 3) {
        const size = (1 - x / 310) * (15 + level * 18) * (1 + random());
        pine(x, y + x * .24 + 4, size, color);
      }
    }
    ctx.restore();
  }
  ctx.globalCompositeOperation = "destination-in";
  for (const [x, y, stops] of [[700, 0, [.02, .21, .79, .98]], [0, 245, [0, .08, .79, .99]]]) {
    const fade = ctx.createLinearGradient(0, 0, x, y);
    stops.forEach((stop, i) => fade.addColorStop(stop, i === 0 || i === 3 ? "transparent" : "black"));
    ctx.fillStyle = fade;
    ctx.fillRect(0, 0, 700, 245);
  }
}

compass(document.getElementById("compass").getContext("2d"));
valley(document.getElementById("landscape").getContext("2d"));
