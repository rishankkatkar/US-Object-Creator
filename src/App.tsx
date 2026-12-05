/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

const ZIP_PATH = "/US-Object-Creator-ai-studio-fix.zip";

const INCLUDED_FILES = [
  "server.py",
  "researcher.py",
  "text_parser.py",
  "ubox_builder.py",
  "chat_assistant.py",
  "static/index.html",
  "templates/ (all 37 Universe Sandbox 36.1 object & simulation templates)",
  "Start_US_Tool.bat",
  "README.md",
];

export default function App() {
  return (
    <div className="min-h-screen bg-[#070a12] text-[#eef2ff] flex items-center justify-center p-6">
      <div className="max-w-xl w-full rounded-2xl border border-[#637eb6]/30 bg-[#111827]/90 p-7 shadow-2xl space-y-5">
        <div className="space-y-1">
          <p className="text-xs uppercase tracking-wider text-emerald-400 font-semibold">
            Python Project Export Ready
          </p>
          <h1 className="text-2xl font-bold tracking-tight">
            US-Object-Creator (ai-studio-fix)
          </h1>
          <p className="text-sm text-[#8e9ec0]">
            Clean archive containing only the fixed Python backend, UI, templates, and Windows launcher.
          </p>
        </div>

        <a
          href={ZIP_PATH}
          download="US-Object-Creator-ai-studio-fix.zip"
          className="inline-flex items-center justify-center w-full rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-semibold py-3.5 px-5 text-base transition-colors"
        >
          Download US-Object-Creator-ai-studio-fix.zip
        </a>

        <div className="rounded-xl bg-[#0b101c] border border-[#637eb6]/20 p-4 space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-[#8e9ec0]">
            Included Files (9 root items + templates)
          </div>
          <ul className="text-xs text-[#cbd5e1] space-y-1 list-disc list-inside">
            {INCLUDED_FILES.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl bg-[#0b101c] border border-[#637eb6]/20 p-4 space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-[#8e9ec0]">
            Push to branch ai-studio-fix locally
          </div>
          <pre className="text-xs text-sky-300 overflow-x-auto leading-relaxed">
{`git clone https://github.com/rishankkatkar/US-Object-Creator.git
cd US-Object-Creator
git checkout -b ai-studio-fix
# Extract US-Object-Creator-ai-studio-fix.zip into this folder (overwrite)
git add .
git commit -m "Fix Universe Sandbox research, physics, .ubox export, and UI"
git push -u origin ai-studio-fix`}
          </pre>
        </div>
      </div>
    </div>
  );
}
