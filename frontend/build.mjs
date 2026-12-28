// Vercel serves public assets only. Django handles pages, forms and sessions.
import { cpSync, mkdirSync, writeFileSync } from "node:fs";
const out = ".vercel/output";
mkdirSync(out + "/static", {recursive:true});
cpSync("static", out + "/static/static", {recursive:true});
writeFileSync(out + "/config.json", JSON.stringify({
  version: 3,
  routes: [
    {handle: "filesystem"},
    {src: "/(.*)", dest: "https://eldercare-app-2pwk.onrender.com/$1"}
  ]
}));
