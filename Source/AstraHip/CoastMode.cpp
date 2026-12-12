#include "CoastMode.h"
#include "CoastStage.h"
#include "EngineUtils.h"
#include "InputKeyEventArgs.h"
#include "InputCoreTypes.h"

ACoastMode::ACoastMode()
{
    DefaultPawnClass = nullptr;
    PlayerControllerClass = ACoastController::StaticClass();
}

ACoastController::ACoastController()
{
    bAutoManageActiveCameraTarget = false;
    SetShowMouseCursor(true);
}

void ACoastController::BeginPlay()
{
    Super::BeginPlay();
    if (!IsLocalController()) return;
    for (TActorIterator<ACoastStage> It(GetWorld()); It; ++It)
    {
        Stage = *It;
        SetViewTarget(*It);
        break;
    }
    FInputModeGameAndUI Input;
    Input.SetHideCursorDuringCapture(false).SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
    SetInputMode(Input);
}

bool ACoastController::InputKey(const FInputKeyEventArgs& Params)
{
    if (Stage.IsValid() && Params.Key == EKeys::LeftMouseButton)
    {
        if (Params.Event == IE_Pressed || Params.Event == IE_DoubleClick)
            bDragging = GetMousePosition(LastPoint.X, LastPoint.Y);
        if (Params.Event == IE_Released) bDragging = false;
    }
    if (Stage.IsValid() && Params.Event == IE_Pressed)
    {
        if (Params.Key == EKeys::MouseScrollUp || Params.Key == EKeys::MouseScrollDown)
        {
            Stage->Zoom(Params.Key == EKeys::MouseScrollUp ? 1.f : -1.f);
            return true;
        }
        if (Params.Key == EKeys::SpaceBar) { Stage->Action(TEXT("Pause")); return true; }
        if (Params.Key == EKeys::Home) { Stage->Action(TEXT("Home")); return true; }
    }
    return Super::InputKey(Params);
}

void ACoastController::PlayerTick(float DeltaSeconds)
{
    Super::PlayerTick(DeltaSeconds);
    if (!bDragging || !Stage.IsValid()) return;
    FVector2D Now;
    if (!IsInputKeyDown(EKeys::LeftMouseButton) || !GetMousePosition(Now.X, Now.Y))
    {
        bDragging = false;
        return;
    }
    const FVector2D Travel = Now - LastPoint;
    LastPoint = Now;
    if (!Travel.IsNearlyZero()) Stage->Orbit(Travel.X,Travel.Y);
}
