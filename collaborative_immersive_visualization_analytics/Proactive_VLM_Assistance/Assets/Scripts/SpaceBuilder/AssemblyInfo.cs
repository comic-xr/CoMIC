using System.Runtime.CompilerServices;

// The CSV and JSON readers are internal to the module but tested directly, in EditMode and through the .NET harness.
[assembly: InternalsVisibleTo("ProactiveVLM.Tests.EditMode")]

// The offer eval's case writer reads the requests the Space posts, and adds to them, with the JSON reader and writer.
[assembly: InternalsVisibleTo("ProactiveVLM.Tests.PlayMode")]
