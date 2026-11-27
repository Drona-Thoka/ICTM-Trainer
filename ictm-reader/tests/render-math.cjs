const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const Module = require('node:module')
const ts = require('typescript')
const React = require('react')
const { renderToStaticMarkup } = require('react-dom/server')

// Exercise the actual TSX component using the project's existing compiler.
const filename = resolve(__dirname, '../src/MathText.tsx')
const component = new Module(filename, module)
component.filename = filename
component.paths = Module._nodeModulePaths(resolve(__dirname, '../src'))
component._compile(ts.transpileModule(readFileSync(filename, 'utf8'), {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS, esModuleInterop: true },
}).outputText, filename)
function render(text, math = false) {
  return renderToStaticMarkup(React.createElement(component.exports.default, { math }, text))
}

module.exports = { render }
