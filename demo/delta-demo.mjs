// Demo clip for the pooled network search. Render with:
//   node ~/simcraft/skills/video/scripted-screencast/scripts/render.mjs delta-demo.mjs --preview
//   node ~/simcraft/skills/video/scripted-screencast/scripts/render.mjs delta-demo.mjs
// Needs the web app on :3000 and the API on :8000. Searches run live: start the API with an empty
// DELTA_CACHE so the waits show real Claude time. `realtime` on a wait is a local simcraft patch.
const CFO = "A fractional CFO with experience of fundraising for German GmbHs";
const ZALANDO = "Who could introduce me to someone at Zalando working on logistics or supply chain?";

export default {
  url: "http://localhost:3000",
  viewport: { width: 1280, height: 720 },
  look: { background: "sky", title: "Who do we know?" },
  css: "nextjs-portal{display:none!important}", // hide the Next.js dev badge

  steps: [
    { caption: "Pick an example request" },
    { click: { role: "button", name: CFO } },
    { caption: "The LLM reads and ranks the profiles" },
    { wait: "button.example.current:has-text('fractional CFO')", realtime: true, timeout: 120000, hold: 400 },
    { caption: "Every match comes with a route" },
    { scroll: ".output", offset: 24, hold: 3800 },
    { caption: "Now search as Tom" },
    { click: "label.chip:has-text('Tom')", hold: 700 },
    { caption: "" },
    { click: { role: "button", name: ZALANDO } },
    { caption: "Searching live as Tom" },
    { wait: "button.example.current:has-text('Zalando')", realtime: true, timeout: 120000, hold: 400 },
    { caption: "Tom's own contacts show as direct" },
    { scroll: ".output", offset: 24, hold: 3800 },
    { caption: "" },
    { scroll: 320, hold: 2800 },
  ],
};
