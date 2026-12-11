# 017 tasks

Depends on 016 (the cube is one of the overlays in R6).

| # | Task | R | Acceptance | Verify | Files |
|---|---|---|---|---|---|
| T1 | Button in the canvas bar; `mode` state, native request with fill fallback, `fullscreenchange`, focus back | R1, R2 | R1.a, R2.a, R2.b | e2e | `index.html`, `app.js` |
| T2 | Fill mode CSS (`.main` fixed) and `inert` on the other regions | R3, R6 | R3.a, R6.a | e2e | `style.css`, `app.js` |
| T3 | Esc order in fill and native modes | R4 | R4.a | e2e | `app.js` |
| T4 | New `e2e/fullscreen.spec.ts` incl. the three preservation cases | R5 + all | R5.a and all above | `npx playwright test` | `e2e/` |
