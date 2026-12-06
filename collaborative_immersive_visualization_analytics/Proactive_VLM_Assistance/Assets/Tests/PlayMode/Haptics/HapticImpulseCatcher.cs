using System;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.InputSystem.Utilities;
using UnityEngine.InputSystem.XR.Haptics;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Catches each haptic impulse the Input System sends a device, from when it's made until it's disposed of, and
    /// lets the command go on, as to a device that pulses.
    /// </summary>
    /// <remarks>
    /// A device is pulsed by a command the Input System hands to its runtime, which the Input System's test fixture
    /// keeps to itself, so the command is caught on the way, through <see cref="InputSystem.onDeviceCommand"/>. Its
    /// callback takes a pointer to the command, so this is in an assembly of its own, the one test assembly that allows
    /// unsafe code.
    /// </remarks>
    public sealed class HapticImpulseCatcher : IDisposable
    {
        /// <summary>The type of the command a device is sent to pulse: XRI's haptic impulse.</summary>
        private static readonly FourCC HapticImpulseCommand = new SendHapticImpulseCommand().typeStatic;

        private readonly Action<InputDevice, float, float> _caught;

        /// <param name="caught">Given each impulse: the device, its amplitude (0 to 1) and its duration in seconds.</param>
        public unsafe HapticImpulseCatcher(Action<InputDevice, float, float> caught)
        {
            _caught = caught;
            InputSystem.onDeviceCommand += Catch;
        }

        public unsafe void Dispose() => InputSystem.onDeviceCommand -= Catch;

        private unsafe long? Catch(InputDevice device, InputDeviceCommand* command)
        {
            if (command->type != HapticImpulseCommand) return null;
            // After the command's header: the motor channel, then the amplitude and the duration.
            var payload = (byte*)command->payloadPtr;
            _caught(device, *(float*)(payload + sizeof(int)), *(float*)(payload + sizeof(int) + sizeof(float)));
            return null;
        }
    }
}
