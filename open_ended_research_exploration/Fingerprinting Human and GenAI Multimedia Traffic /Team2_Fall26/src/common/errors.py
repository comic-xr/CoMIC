class ProjectError(Exception):
    pass


class ConfigError(ProjectError):
    pass


class MissingDependencyError(ProjectError):
    pass


class InvalidCaptureError(ProjectError):
    pass


class SafetyError(ProjectError):
    pass


class ValidationInputError(ProjectError):
    pass
