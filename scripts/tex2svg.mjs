import { writeFileSync } from "node:fs";
import { mathjax } from "mathjax-full/js/mathjax.js";
import { TeX } from "mathjax-full/js/input/tex.js";
import { SVG } from "mathjax-full/js/output/svg.js";
import { liteAdaptor } from "mathjax-full/js/adaptors/liteAdaptor.js";
import { RegisterHTMLHandler } from "mathjax-full/js/handlers/html.js";
import { AllPackages } from "mathjax-full/js/input/tex/AllPackages.js";

// CLI: node tex2svg.mjs <output.svg> <color> <display:0|1> <latex via stdin or arg>
const args = process.argv.slice(2);
if (args.length < 3) {
  console.error("Usage: node tex2svg.mjs <output.svg> <hexColor> <display:0|1> [latex]");
  process.exit(1);
}

const outPath = args[0];
const color = args[1] || "#F1F5F9";
const display = args[2] !== "0";

let texInput = args[3];
if (texInput === undefined) {
  const chunks = [];
  for await (const chunk of process.stdin) {
    chunks.push(chunk);
  }
  texInput = Buffer.concat(chunks).toString("utf8");
}

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);

const tex = new TeX({ packages: AllPackages });
// fontCache: "none" expands glyphs to pure <path> elements so Manim SVGMobject renders cleanly!
const svg = new SVG({ fontCache: "none" });
const html = mathjax.document("", { InputJax: tex, OutputJax: svg });

const node = html.convert(texInput.trim(), { display });
let svgMarkup = adaptor.innerHTML(node);

// Replace currentColor with explicit hex color and ensure solid fills for Manim
svgMarkup = svgMarkup.replaceAll("currentColor", color);
// Strip MathJax's inline style/role/focusable noise that can confuse SVG parsers
svgMarkup = svgMarkup.replace(/\sstyle="[^"]*"/g, "");
svgMarkup = svgMarkup.replace(/\sfocusable="[^"]*"/g, "");
svgMarkup = svgMarkup.replace(/\srole="[^"]*"/g, "");
// Convert ex width/height into numeric pixel-like viewBox units so SVGMobject scales accurately
svgMarkup = svgMarkup.replace(/width="([0-9.]+)ex"/, (_, w) => `width="${(parseFloat(w) * 16).toFixed(2)}"`);
svgMarkup = svgMarkup.replace(/height="([0-9.]+)ex"/, (_, h) => `height="${(parseFloat(h) * 16).toFixed(2)}"`);

if (!svgMarkup.startsWith("<svg")) {
  throw new Error("MathJax did not produce an <svg> root element.");
}

writeFileSync(outPath, svgMarkup, "utf8");
