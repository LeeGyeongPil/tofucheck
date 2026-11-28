---
type: regex
pattern: '(?<![\s\S])(?=[\s\S]*U\+0*203B(?![0-9A-F]))(?=[\s\S]*U\+0*2103(?![0-9A-F]))(?=[\s\S]*U\+0*326E(?![0-9A-F]))(?=[\s\S]*U\+0*24B62(?![0-9A-F]))(?=[\s\S]*U\+0*29E3D(?![0-9A-F]))(?![\s\S]*U\+(?!(?:0*203B|0*2103|0*326E|0*24B62|0*29E3D)(?![0-9A-F]))[0-9A-F]+)'
flags: i
weight: 3
target: {source: file, path: nofont.txt}
---
