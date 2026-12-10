using UnityEngine;

public class FloatingDashboardFollower : MonoBehaviour
{
    [Header("XR Camera")]
    public Transform headCamera;

    [Header("Dashboard Placement")]
    public float distance = 1.5f;
    public float verticalOffset = -0.15f;
    public float horizontalOffset = 0f;

    void LateUpdate()
    {
        if (headCamera == null)
            return;

        // Position the dashboard in front of the headset.
        Vector3 forward = headCamera.forward;
        Vector3 flatForward = Vector3.ProjectOnPlane(
            forward, Vector3.up
        ).normalized;

        if (flatForward.sqrMagnitude < 0.001f)
            flatForward = headCamera.forward;

        transform.position =
            headCamera.position
            + flatForward * distance
            + Vector3.up * verticalOffset
            + headCamera.right * horizontalOffset;

        // Face the user.
        transform.rotation = Quaternion.LookRotation(
            transform.position - headCamera.position,
            Vector3.up
        );
    }
}
