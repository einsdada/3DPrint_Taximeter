# Frontend

Vue 3 + Vite frontend for the 3D Print Taximeter web application.

## Commands

```powershell
pnpm install
pnpm dev
pnpm build
```

The production build is written to `dist/`. Django serves it from `src/frontend/dist/` at `/static/`; after frontend changes run `pnpm build` again.

## Main files

- `src/views/VisitorQuoteView.vue`: visitor quoting and order submission form
- `src/components/OrderConfirmationModal.vue`: order confirmation modal
- `src/services/visitorApi.js`: public API requests
