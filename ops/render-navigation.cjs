// Обновить статические ссылки после изменения общего меню: node ops/render-navigation.cjs
const fs = require("node:fs");
const path = require("node:path");
const dir = path.resolve(process.env.MULTILINGO_STATIC || path.join(__dirname, "../web_demo/static"));
const { headerMarkup } = require(path.join(dir, "src/header.js"));

function render(page) {
  const name = path.join(dir, page + ".html");
  const source = fs.readFileSync(name, "utf8");
  const placeholder = /<header id="site-header">[\s\S]*?<\/header>/;
  if (!placeholder.test(source) || !source.includes('data-page="' + page + '"')) {
    throw new Error("Проверь шапку страницы " + page);
  }
  const header = headerMarkup(page).replace(/ +>/g, ">").replace(/\n\s*\n/g, "\n");
  return source.replace(placeholder, () => '<header id="site-header">' + header + "\n  </header>");
}

const pages = ["index", "grammar-practice"];
if (require.main === module) {
  for (const page of pages) fs.writeFileSync(path.join(dir, page + ".html"), render(page));
}
module.exports = { pages, render };
