#include "CoastMode.h"
#include "CoastStage.h"
#include "Surface/CoastSpray.h"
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
    if (Stage.IsValid() && (Params.Key==EKeys::MiddleMouseButton || Params.Key==EKeys::Z || Params.Key==EKeys::X))
    {
        Super::InputKey(Params);
        if (Params.Event==IE_Pressed && !PadKey.IsValid())
        {
            FVector Origin,Ray;
            const bool Started=Params.Key==EKeys::MiddleMouseButton
                ? DeprojectMousePositionToWorld(Origin,Ray) && Stage->PressAt(Origin,Ray)
                : Stage->PressSide(Params.Key==EKeys::Z ? -1 : 1);
            if (Started) PadKey=Params.Key;
        }
        if (Params.Event==IE_Released && Params.Key==PadKey)
        {
            Stage->ReleasePad();
            PadKey=FKey();
        }
        return true;
    }
    if (Stage.IsValid() && Params.Key == EKeys::RightMouseButton)
    {
        // Keep PlayerInput's key state current for IsInputKeyDown in PlayerTick.
        Super::InputKey(Params);
        bSpraying = Params.Event != IE_Released && Params.Event != IE_Axis;
        if (!bSpraying && Stage->Spray)
            Stage->Spray->SetAim(false,FVector::ZeroVector,FVector::ZeroVector);
        return true;
    }
    if (Stage.IsValid() && Params.Key == EKeys::LeftMouseButton)
    {
        if (Params.Event == IE_Pressed || Params.Event == IE_DoubleClick)
            bDragging = GetMousePosition(LastPoint.X, LastPoint.Y);
        if (Params.Event == IE_Released) bDragging = false;
    }
    if (Stage.IsValid() && Params.Event == IE_Pressed)
    {
        const FKey Keys[] = {EKeys::One,EKeys::Two,EKeys::Three,EKeys::Four,EKeys::Five,EKeys::Six,EKeys::F,EKeys::C};
        const FName Names[] = {TEXT("Sand"),TEXT("Mud"),TEXT("Foam"),TEXT("Water"),TEXT("Milk"),TEXT("Juice"),TEXT("Spray"),TEXT("Rinse")};
        for (int32 I=0;I<UE_ARRAY_COUNT(Keys);++I)
        {
            if (Params.Key==Keys[I]) { Stage->Action(Names[I]); return true; }
        }
        if (Params.Key == EKeys::MouseScrollUp || Params.Key == EKeys::MouseScrollDown)
        {
            Stage->Zoom(Params.Key == EKeys::MouseScrollUp ? 1.f : -1.f);
            return true;
        }
        if (Params.Key == EKeys::SpaceBar) { Stage->Action(TEXT("Pause")); return true; }
        if (Params.Key == EKeys::Home) { Stage->Action(TEXT("Home")); return true; }
        if (Params.Key == EKeys::B) { Stage->Action(TEXT("Rabbit")); return true; }
        if (Params.Key == EKeys::H) { Stage->Action(TEXT("Portrait")); return true; }
    }
    return Super::InputKey(Params);
}

void ACoastController::PlayerTick(float DeltaSeconds)
{
    Super::PlayerTick(DeltaSeconds);
    if (PadKey.IsValid() && !IsInputKeyDown(PadKey))
    {
        if (Stage.IsValid()) Stage->ReleasePad();
        PadKey=FKey();
    }
    if (bSpraying && Stage.IsValid() && Stage->Spray)
    {
        FVector Origin=FVector::ZeroVector, Ray=FVector::ZeroVector;
        bSpraying=IsInputKeyDown(EKeys::RightMouseButton) && DeprojectMousePositionToWorld(Origin,Ray);
        Stage->Spray->SetAim(bSpraying,Origin,Ray);
    }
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
