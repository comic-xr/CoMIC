using UnityEngine;

public class FiregroundTwinWorld : MonoBehaviour
{
    public Transform headCamera;
    public float distance = 3f;
    public float floorDrop = 1.2f;

    private Material wallMat;
    private Material floorMat;
    private Material fireMat;
    private Material victimMat;
    private Material safeMat;
    private Material robotMat;
    private Material hazardMat;

    void Start()
    {
        if (headCamera == null && Camera.main != null)
            headCamera = Camera.main.transform;

        if (headCamera == null)
        {
            Debug.LogError(
                "FiregroundTwinWorld: Assign the XR Main Camera."
            );
            return;
        }

        CreateMaterials();
        PlaceWorld();
        BuildFireground();
    }

    
    void CreateMaterials()
    {
        wallMat = MakeMaterial(
            new Color(0.55f, 0.58f, 0.62f));

        floorMat = MakeMaterial(
            new Color(0.24f, 0.27f, 0.30f));

        fireMat = MakeMaterial(
            new Color(1f, 0.16f, 0.015f));

        victimMat = MakeMaterial(Color.yellow);

        safeMat = MakeMaterial(Color.green);

        robotMat = MakeMaterial(Color.cyan);

        hazardMat = MakeMaterial(
            new Color(0.45f, 0.48f, 0.52f)
        );
    }


    Material MakeMaterial(Color color)
    {
        Shader shader = Shader.Find("Universal Render Pipeline/Lit");

        if (shader == null)
            shader = Shader.Find("Standard");

        Material mat = new Material(shader);
        mat.color = color;
        return mat;
    }

    void PlaceWorld()
    {
        Vector3 forward = Vector3.ProjectOnPlane(
            headCamera.forward, Vector3.up
        ).normalized;

        if (forward.sqrMagnitude < 0.001f)
            forward = Vector3.forward;

        transform.position =
            headCamera.position
            + forward * distance
            - Vector3.up * floorDrop;

        // Local +Z points away from the viewer.
        transform.rotation = Quaternion.LookRotation(
            forward, Vector3.up
        );
    }

    void BuildFireground()
    {
        // Building floor
        CreateBlock(
            "BuildingFloor",
            new Vector3(0, 0, 0),
            new Vector3(6, 0.15f, 4),
            floorMat
        );

        // Back wall
        CreateBlock(
            "BackWall",
            new Vector3(0, 1.5f, 2),
            new Vector3(6, 3, 0.15f),
            wallMat
        );

        // Side walls
        CreateBlock(
            "LeftWall",
            new Vector3(-3, 1.5f, 0),
            new Vector3(0.15f, 3, 4),
            wallMat
        );

        CreateBlock(
            "RightWall",
            new Vector3(3, 1.5f, 0),
            new Vector3(0.15f, 3, 4),
            wallMat
        );

       
        // Interior walls matching the TacticalMap

        CreateBlock(
            "InteriorWall01",
            new Vector3(-1f, 1.5f, 0.6f),
            new Vector3(0.15f, 3f, 2.6f),
            wallMat
        );

        CreateBlock(
            "InteriorWall02",
            new Vector3(1f, 1.5f, -0.6f),
            new Vector3(0.15f, 3f, 2.6f),
            wallMat
        );

        CreateBlock(
            "InteriorWall03",
            new Vector3(0f, 1.5f, 0.6f),
            new Vector3(2f, 3f, 0.15f),
            wallMat
        );


        // Victim in the upper-right area
        CreateBlock(
            "VictimMarker",
            new Vector3(1.75f, 0.5f, 1f),
            new Vector3(0.5f, 1f, 0.5f),
            victimMat
        );

        // Separate hazard in the lower-right area
        CreateBlock(
            "HazardMarker",
            new Vector3(1.75f, 0.5f, -1f),
            new Vector3(0.5f, 1f, 0.5f),
            hazardMat
        );


        // Firefighter near the left side
        CreateBlock(
            "FireMarker",
            new Vector3(-2.5f, 0.55f, 0.75f),
            new Vector3(0.35f, 1.1f, 0.35f),
            fireMat
        );


        Debug.Log("Fireground twin created.");
        BakeNavMesh();
    }

    void BakeNavMesh()
    {
        Unity.AI.Navigation.NavMeshSurface surface =
            gameObject.AddComponent<Unity.AI.Navigation.NavMeshSurface>();

        surface.collectObjects =
            Unity.AI.Navigation.CollectObjects.Children;
        surface.useGeometry =
            UnityEngine.AI.NavMeshCollectGeometry.RenderMeshes;
        surface.BuildNavMesh();

        Debug.Log("Fireground NavMesh baked.");
    }

    void CreateBlock(
        string objectName,
        Vector3 localPosition,
        Vector3 scale,
        Material material)
    {
        GameObject block = GameObject.CreatePrimitive(
            PrimitiveType.Cube
        );

        block.name = objectName;
        block.transform.SetParent(transform, false);
        block.transform.localPosition = localPosition;
        block.transform.localScale = scale;

        Renderer renderer = block.GetComponent<Renderer>();
        renderer.material = material;

        if (objectName == "BackWall" ||
            objectName == "LeftWall" ||
            objectName == "RightWall" ||
            objectName.StartsWith("InteriorWall"))
        {
            Unity.AI.Navigation.NavMeshModifier modifier =
                block.AddComponent<Unity.AI.Navigation.NavMeshModifier>();

            modifier.overrideArea = true;
            modifier.area = 1;
        }
    }
}
