// Model gpt-6.3-astra, reasoning effort max.
#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Components/Button.h"
#include "PosePanelGPT63Astra.generated.h"

class ACoastStage;
class UProgressBar;
class USlider;
class UTextBlock;

/** A command button with two designer-editable appearances. */
UCLASS()
class ASTRAHIP_API UPoseActionButtonGPT63Astra : public UButton
{
	GENERATED_BODY()

public:
	UPROPERTY(EditAnywhere, Category = "Action")
	FName Action;

	UPROPERTY(EditAnywhere, Category = "Action")
	FButtonStyle SelectedStyle;

	UPROPERTY(EditAnywhere, Category = "Action")
	bool bSelected = false;

	void SetSelected(bool bValue);
	virtual void SynchronizeProperties() override;

	UFUNCTION()
	void Dispatch();
};

/** Binds the saved WBP_PosePanel_GPT63Astra hierarchy to the current scene. */
UCLASS(Abstract)
class ASTRAHIP_API UPosePanelGPT63Astra : public UUserWidget
{
	GENERATED_BODY()

public:
	void Connect(ACoastStage* Stage);
	void Refresh();
	void RunAction(FName Action);

protected:
	virtual FReply NativeOnPreviewKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent) override;

private:
	UPROPERTY(Transient)
	TArray<TObjectPtr<UPoseActionButtonGPT63Astra>> Controls;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<USlider> MoistureSlider;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UProgressBar> MoistureFill;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> MoistureAmount;

	UPROPERTY(meta = (BindWidgetOptional))
	TObjectPtr<UTextBlock> PlaybackState;

	TWeakObjectPtr<ACoastStage> Scene;
	bool bSynchronizing = false;
	int32 LastPercent = INDEX_NONE;
	TOptional<bool> LastPaused;

	UFUNCTION()
	void ChangeMoisture(float Value);

	void DisplayMoisture(float Value);
};
