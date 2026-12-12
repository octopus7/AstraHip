#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"
#include "CoastMode.generated.h"

class ACoastStage;

UCLASS()
class ACoastController : public APlayerController
{
    GENERATED_BODY()
public:
    ACoastController();
    virtual bool InputKey(const FInputKeyEventArgs& Params) override;
    virtual void PlayerTick(float DeltaSeconds) override;
    virtual void BeginPlay() override;
private:
    TWeakObjectPtr<ACoastStage> Stage;
    FVector2D LastPoint = FVector2D::ZeroVector;
    bool bDragging = false;
    bool bSpraying = false;
    FKey PadKey;
};

UCLASS()
class ACoastMode : public AGameModeBase
{
    GENERATED_BODY()
public:
    ACoastMode();
};
