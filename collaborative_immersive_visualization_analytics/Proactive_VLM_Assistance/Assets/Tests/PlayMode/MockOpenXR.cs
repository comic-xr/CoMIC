using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using NUnit.Framework;
using NUnit.Framework.Interfaces;
using NUnit.Framework.Internal;
using UnityEngine;
using UnityEngine.XR;
using UnityEngine.XR.Management;
using UnityEngine.XR.OpenXR.Features.Mock;

namespace ProactiveVLM.Tests
{
    /// <summary>
    /// Runs XR, for one test, on OpenXR's Mock Runtime, which ships with the OpenXR package: a headset with no device,
    /// a Quest 2's eyes (1512x1680 each, its field of view), whose session reaches focused by itself, so the Space
    /// renders real stereo eye images with no headset. The study's OpenXR settings are left as they are: the Mock
    /// Runtime feature is turned on in memory for the test, never saved, and turned back off after it.
    /// </summary>
    /// <remarks>
    /// The eyes render only in the editor with its window: in batch mode no XR frame is ever rendered, so the eyes
    /// have no image and no view. A test that starts it is marked <see cref="NeedsTheEditorWindowAttribute"/>.
    /// </remarks>
    public sealed class MockOpenXR
    {
        /// <summary>Why a test on the Mock Runtime doesn't run in batch mode.</summary>
        public const string NotInBatchMode = "Needs the editor's window: in batch mode no XR frame renders, so the " +
                                             "eyes have no image. Run it without -batchmode (README, \"The left eye\").";

        private bool _wasEnabled;
        private bool _wasIgnoringValidation;
        private bool _started;

        private static XRManagerSettings Manager =>
            XRGeneralSettings.Instance != null ? XRGeneralSettings.Instance.Manager : null;

        /// <summary>The XR display the Mock Runtime drives, once started.</summary>
        public static XRDisplaySubsystem Display
        {
            get
            {
                var displays = new List<XRDisplaySubsystem>();
                SubsystemManager.GetInstances(displays);
                return displays.FirstOrDefault(d => d.running);
            }
        }

        /// <summary>
        /// Stops whatever XR runs, such as the headset's own runtime started with the editor's play mode, and starts
        /// the Mock Runtime, returning once its eyes render, within 10 s of real time.
        /// </summary>
        public IEnumerator Start()
        {
            Assert.That(Application.isBatchMode, Is.False, NotInBatchMode);
            var manager = Manager;
            Assert.That(manager, Is.Not.Null, "the project has no XR Plug-in Management settings");
            StopLoader(manager);

            var mock = MockRuntime.Instance;
            Assert.That(mock, Is.Not.Null, "the OpenXR settings have no Mock Runtime feature");
            _wasEnabled = mock.enabled;
            _wasIgnoringValidation = mock.ignoreValidationErrors;
            mock.enabled = true;
            mock.ignoreValidationErrors = true;
            MockRuntime.ResetDefaults();
            _started = true;

            manager.InitializeLoaderSync();
            Assert.That(manager.activeLoader, Is.Not.Null, "OpenXR didn't start on the Mock Runtime");
            manager.StartSubsystems();
            yield return TestSpace.WaitFor(() => Display != null && XRSettings.eyeTextureWidth > 0, 10);
            Assert.That(XRSettings.eyeTextureWidth, Is.GreaterThan(0), "the Mock Runtime's eyes never rendered");
        }

        /// <summary>Stops the Mock Runtime and turns its feature back off; nothing, if it never started.</summary>
        public void Stop()
        {
            if (!_started) return;
            StopLoader(Manager);
            var mock = MockRuntime.Instance;
            mock.enabled = _wasEnabled;
            mock.ignoreValidationErrors = _wasIgnoringValidation;
            _started = false;
        }

        private static void StopLoader(XRManagerSettings manager)
        {
            if (manager == null || manager.activeLoader == null) return;
            manager.StopSubsystems();
            manager.DeinitializeLoader();
        }
    }

    /// <summary>
    /// Ignores a test, or every test of a fixture, in batch mode, before its set-up runs: one on the Mock Runtime
    /// (<see cref="MockOpenXR"/>), whose eyes render only in the editor with its window.
    /// </summary>
    [AttributeUsage(AttributeTargets.Class | AttributeTargets.Method)]
    public sealed class NeedsTheEditorWindowAttribute : NUnitAttribute, IApplyToTest
    {
        public void ApplyToTest(Test test)
        {
            if (!Application.isBatchMode || test.RunState == RunState.NotRunnable) return;
            test.RunState = RunState.Ignored;
            test.Properties.Set(PropertyNames.SkipReason, MockOpenXR.NotInBatchMode);
        }
    }
}
