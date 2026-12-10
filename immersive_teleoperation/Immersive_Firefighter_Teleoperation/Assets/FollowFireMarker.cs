
using UnityEngine;

public class FollowFireMarker : MonoBehaviour
{
    public FiregroundTwinWorld fireground;

    void Start()
    {
        if (fireground == null)
            return;

        Transform fireMarker = fireground.transform.Find("FireMarker");

        if (fireMarker != null)
        {
            transform.position = fireMarker.position;
        }
        else
        {
            Debug.LogWarning("FireMarker was not found.");
        }
    }
}
