# com.followthrough.api

Root package of the FollowThrough REST API. It holds the Spring Boot entry
point, and the packages below it follow a conventional layered split:
controllers call services, services use repositories and the domain
entities, and DTOs are what crosses the HTTP boundary.

| Item | What it is |
| --- | --- |
| `FollowthroughApiApplication.java` | `@SpringBootApplication` entry point; `main` calls `SpringApplication.run` |
| [config/](config/README.md) | Async thread pool, CORS, OpenAPI metadata, demo-data seeder |
| [controller/](controller/README.md) | REST endpoints |
| [service/](service/README.md) | Business logic, upload processing, storage and telemetry seams |
| [domain/](domain/README.md) | JPA entities, embeddables and enums |
| [dto/](dto/README.md) | Request and response records |
| [repository/](repository/README.md) | Spring Data JPA repositories |
| [security/](security/README.md) | JWT authentication and the security filter chain |
| [exception/](exception/README.md) | Application exceptions and the global error handler |

Run it with `./mvnw spring-boot:run` from `springboot/` (see the
[module README](../../../../../../README.md) for the required
`FOLLOWTHROUGH_JWT_SECRET`). `FollowthroughApiApplicationTests` in the
[matching test package](../../../../../test/java/com/followthrough/api/README.md)
checks that the full application context starts.
