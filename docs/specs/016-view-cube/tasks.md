# 016 tasks

| # | Task | R | Acceptance | Verify | Files |
|---|---|---|---|---|---|
| T1 | Three new `VIEW_DIRS`; `onOrient` after each render with the cube matrix `F · R · B` and the drawn faces | R1–R3 | R2.a, R3.a | e2e | `scene.js` |
| T2 | Cube markup (six faces, four triangles), CSS 3D, `<select>` options | R1, R5, R6c, R7 | R1.a, R6.c, R7.a | e2e | `index.html`, `style.css` |
| T3 | Wire the cube: matrix, tabindex/aria-hidden, focus move, face and triangle clicks, `aria-pressed`; Shift+1…7 | R4–R6 | R4.a, R5.a, R6.a, R6.b | e2e | `ui.js`, `app.js` |
| T4 | New `e2e/viewcube.spec.ts`; update the widget-text checks in `layout.spec.ts`, `view.spec.ts` | all | R4.b and all above | `npx playwright test` | `e2e/` |
