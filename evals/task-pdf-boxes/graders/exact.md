---
type: regex
pattern: '(?<![\s\S])(?=[\s\S]*U\+0*2460(?![0-9A-F]))(?=[\s\S]*U\+0*33A1(?![0-9A-F]))(?=[\s\S]*U\+0*B9E4(?![0-9A-F]))(?=[\s\S]*U\+0*CD9C(?![0-9A-F]))(?=[\s\S]*U\+0*FF21(?![0-9A-F]))(?![\s\S]*U\+(?!(?:0*2460|0*33A1|0*B9E4|0*CD9C|0*FF21)(?![0-9A-F]))[0-9A-F]+)'
flags: i
weight: 3
target: {source: file, path: boxes.txt}
---
