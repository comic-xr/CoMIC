using UnityEngine;
using UnityEngine.Networking;
using System.Collections;

public class SimpleLLM : MonoBehaviour
{
    [Header("Python Server")]
    public string serverURL = "http://10.166.190.37:5000/radio";

    public void SendMessageToLLM(RadioMessage msg)
    {
        StartCoroutine(SendRequest(msg));
    }

    private IEnumerator SendRequest(RadioMessage msg)
    {
        string messageJson = JsonUtility.ToJson(msg);

        string json =
            "{\"message\":" + messageJson + "}";

        UnityWebRequest request =
            new UnityWebRequest(serverURL, "POST");

        byte[] body =
            System.Text.Encoding.UTF8.GetBytes(json);

        request.uploadHandler =
            new UploadHandlerRaw(body);

        request.downloadHandler =
            new DownloadHandlerBuffer();

        request.SetRequestHeader(
            "Content-Type",
            "application/json"
        );

        Debug.Log("Sending radio message to LLM...");

        yield return request.SendWebRequest();

        if (request.result != UnityWebRequest.Result.Success)
        {
            Debug.LogError(
                "LLM ERROR: " + request.error
            );

            yield break;
        }

        Debug.Log(
            "LLM RESPONSE: " +
            request.downloadHandler.text
        );
    }
}
