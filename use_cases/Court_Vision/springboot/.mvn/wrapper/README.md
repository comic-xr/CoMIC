# .mvn/wrapper

Configuration for the Maven wrapper, so the API builds without a local
Maven installation.

| File | What it is |
| --- | --- |
| `maven-wrapper.properties` | Wrapper 3.3.4, `distributionType=only-script`, downloads Apache Maven 3.9.16 from Maven Central |

With `only-script` there is no `maven-wrapper.jar`: `mvnw` (or `mvnw.cmd`
on Windows) downloads and unpacks the Maven distribution into
`~/.m2/wrapper/` on first use and runs it from there. The jar name is
listed in `../../.gitignore` in case another wrapper type is ever used.

To check the wrapper works, from `springboot/`:

```bash
./mvnw -v
```

See the [module README](../../README.md) for the build and test commands.
