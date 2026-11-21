---
type: regex
pattern: '(?<![\s\S])(?=[\s\S]*U\+0*2116(?![0-9A-F]))(?=[\s\S]*U\+0*33A1(?![0-9A-F]))(?=[\s\S]*U\+0*9AD9(?![0-9A-F]))(?=[\s\S]*U\+0*AD0C(?![0-9A-F]))(?=[\s\S]*U\+0*B620(?![0-9A-F]))(?=[\s\S]*U\+0*FF05(?![0-9A-F]))(?![\s\S]*U\+(?!(?:0*2116|0*33A1|0*9AD9|0*AD0C|0*B620|0*FF05)(?![0-9A-F]))[0-9A-F]+)'
flags: i
weight: 3
target: {source: file, path: lost.txt}
---
