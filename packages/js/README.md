# clitoapi (Node.js)

```bash
npm install clitoapi
```

```javascript
import { createClitoAPI } from "clitoapi";

const client = createClitoAPI({ baseURL: "http://127.0.0.1:8765" });
const r = await client.chat.completions.create({
  model: "stub",
  messages: [{ role: "user", content: "Hello" }],
});
console.log(r.choices[0].message.content);
```

Build from source:

```bash
npm install
npm run build
```

Requires **Node 18+** (`fetch`).

See the repository root README for running the Python gateway.
