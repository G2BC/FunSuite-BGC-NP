| Old address | Opens for a genome | Opens for a Starship |
|---|---|---|
| `#/`, `#/home`, `#/upload`, `#/progress`, `#/pipeline`, `#/help`, `#/rules…` | Unchanged: these pages have no sample | Unchanged |
| `#/bgc-mining`, `#/dashboard`, `#/s/<sample>` alone | `…/all/dashboard` | `…/all/dashboard` |
| `#/bgcs` | `…/all/clusters` | `…/all/dashboard` |
| `#/bgc-annotate` | `…/all/clusters?columns=annotation` | `…/all/genes` |
| `#/chemical-classification`, `#/bioactivity-properties` | `…/all/clusters?columns=chemistry` | `…/all/dashboard` |
| `#/chemical-structure`, `#/discovery`, `#/molecules` | `…/all/compounds` when the sample has the view, else `…/all/clusters?columns=chemistry` | `…/all/dashboard` |
| `#/gene-prediction` | `…/all/dashboard`, with the line that says the sample has no such view | `…/all/gene-prediction` |
| `#/gcf-network` | `…/all/gcf-network` when the sample has the view, else the dashboard with that line | The dashboard with that line |
| `#/bgcs/<id>` | `…/<id>/bgc-mining` | `…/<id>/bgc-mining`; the dashboard when `<id>` is the whole-sequence BGC |
| `#/bgcs/<id>?tab=<tab>` | `…/<id>/<view>`: `consensus` is `bgc-mining`, `annotate` and `genes` are `bgc-annotate`, `structure` is `chemical-structure`, `classification` is `chemical-classification`, `bioactivity` is `bioactivity-properties`, `mobilome` is `starship-machinery`, `synteny` is `synteny` | The same, except `mobilome`, which opens the dashboard |
| `#/visualizer` | The cluster last opened in this browser tab, else the dashboard | The same |
