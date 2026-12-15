# The script editor bundle

The Studio's script box is [CodeMirror 6](https://codemirror.net) (MIT licence), bundled into one file,
`src/html2mp4/web/vendor/codemirror.js`, which is committed so the Studio needs no Node and works offline.
`entry.js` lists the pieces used; the editor itself (colours, folding, autocomplete, keeping the textarea in step) is
`src/html2mp4/web/scripteditor.js`.

To change the bundle (for example to use another CodeMirror piece):

```bash
cd editor
npm install
npm run build
```
