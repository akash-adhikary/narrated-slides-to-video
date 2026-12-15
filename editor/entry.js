// The pieces of CodeMirror 6 the Studio's script editor uses, bundled into web/vendor/codemirror.js as window.CM.
export { EditorState, Compartment, StateEffect, StateField, RangeSetBuilder, EditorSelection, Transaction } from "@codemirror/state";
export { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection, placeholder,
         ViewPlugin, Decoration, WidgetType } from "@codemirror/view";
export { history, defaultKeymap, historyKeymap, indentWithTab } from "@codemirror/commands";
export { foldGutter, foldKeymap, foldService, codeFolding, foldAll, unfoldAll, foldedRanges, foldEffect, unfoldEffect } from "@codemirror/language";
export { search, searchKeymap, highlightSelectionMatches, openSearchPanel } from "@codemirror/search";
export { autocompletion, completionKeymap } from "@codemirror/autocomplete";
export { linter, lintGutter, setDiagnostics } from "@codemirror/lint";
