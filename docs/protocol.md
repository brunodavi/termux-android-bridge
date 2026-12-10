# JSON Lines protocol

Each request and response is one compact JSON object terminated by a newline.
Every response repeats the request `id`.

Request:

```json
{"id":1,"op":"class","name":"android.os.Build"}
```

Success:

```json
{"id":1,"ok":true,"result":{"type":"class","ref":1,"class":"android.os.Build"}}
```

Failure:

```json
{"id":2,"ok":false,"error":{"type":"class_not_found","java_class":"java.lang.ClassNotFoundException","message":"Class not found: nope"}}
```

## Operations

| `op` | Relevant fields | Result |
| --- | --- | --- |
| `ping` | — | `{"pong":true}` |
| `class` | `name` | class descriptor |
| `construct` | `class`, `args` | object/scalar descriptor |
| `call` | `ref`, `method`, `args` | converted result |
| `static_call` | `class`, `method`, `args` | converted result |
| `get_field` | `ref`, `field` | converted value |
| `set_field` | `ref`, `field`, `value` | `{"set":"FIELD"}` |
| `describe` | `ref` | class/member information |
| `to_string` | `ref` | Java `String.valueOf` |
| `release` | `ref` | `{"released":N}` |
| `shutdown` | — | `{"shutdown":true}` |

`class` may be a reference descriptor or a string class name. `ref` may be an
integer or a reference descriptor.

## Value conversion

- JSON scalars: null, boolean, numbers and strings.
- JSON arrays: converted to Java arrays/lists when passed as arguments; Java
  arrays, `Iterable` and `Map` values are returned as JSON arrays/objects.
- Reference descriptors: `{"type":"object","ref":15,"class":"..."}` and
  `{"type":"class","ref":1,"class":"..."}`.
- `java.lang.String` and primitive values are returned as plain JSON scalars,
  not as proxies.

Overload resolution filters by parameter count, then scores primitive/wrapper
compatibility, `String`, object assignability and null. Ties produce
`ambiguous_overload` with the candidate signatures. `InvocationTargetException`
is unwrapped so the original Java exception class and message are reported.
