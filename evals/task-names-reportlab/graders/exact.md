---
type: regex
pattern: '(?<![\s\S])(?=[\s\S]*U\+0*246C(?![0-9A-F]))(?=[\s\S]*U\+0*321C(?![0-9A-F]))(?=[\s\S]*U\+0*3231(?![0-9A-F]))(?=[\s\S]*U\+0*FA11(?![0-9A-F]))(?=[\s\S]*U\+0*29E3D(?![0-9A-F]))(?![\s\S]*U\+(?!(?:0*246C|0*321C|0*3231|0*FA11|0*29E3D)(?![0-9A-F]))[0-9A-F]+)'
flags: i
weight: 3
target: {source: file, path: missing.txt}
---
