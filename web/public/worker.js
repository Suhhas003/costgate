// Runs CostGate's Python engine in the browser. Nothing typed on the site leaves this page.
import { loadPyodide } from "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/pyodide.mjs";

const params = new URL(self.location.href).searchParams;

const ready = (async () => {
  const [py, bundle] = await Promise.all([
    loadPyodide({ packages: ["pydantic", "pyyaml"] }),
    fetch(`engine/costgate.zip?v=${params.get("v")}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.arrayBuffer();
    }),
  ]);
  py.unpackArchive(bundle, "zip");
  return py.pyimport("costgate.web").run;
})();

ready.then(
  () => self.postMessage({ ready: true }),
  (e) => self.postMessage({ failed: String(e) }),
);

self.onmessage = async ({ data }) => {
  try {
    const run = await ready;
    self.postMessage({ id: data.id, reply: run(data.request) });
  } catch (e) {
    self.postMessage({ id: data.id, reply: JSON.stringify({ ok: false, error: `The calculation failed. ${e}` }) });
  }
};
