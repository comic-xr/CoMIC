# dto/common

Types shared across areas.

| File | What it is |
| --- | --- |
| `PageResponse.java` | Generic page wrapper (`content`, `page`, `size`, `totalElements`, `totalPages`, `first`, `last`); `PageResponse.of(page, mapper)` builds one from a Spring Data `Page`. Used by `GET /videos` |

Exercised by the pagination tests in `VideoAssetControllerTest`; see [src/test/.../controller](../../../../../../../test/java/com/followthrough/api/controller/README.md).
