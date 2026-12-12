// Model gpt-6.3-astra, reasoning effort max.
#include "Astra/PosePanelGPT63Astra.h"

#include "Blueprint/WidgetTree.h"
#include "CoastStage.h"
#include "Components/ButtonSlot.h"
#include "Components/ProgressBar.h"
#include "Components/Slider.h"
#include "Components/TextBlock.h"
#include "InputCoreTypes.h"
#include "Widgets/Input/SButton.h"

#define LOCTEXT_NAMESPACE "PosePanel"

void UPoseActionButtonGPT63Astra::SynchronizeProperties()
{
	Super::SynchronizeProperties();
	if (MyButton && bSelected)
	{
		MyButton->SetButtonStyle(&SelectedStyle);
	}
}

void UPoseActionButtonGPT63Astra::SetSelected(bool bValue)
{
	if (bSelected == bValue)
	{
		return;
	}

	bSelected = bValue;
	if (MyButton)
	{
		MyButton->SetButtonStyle(bSelected ? &SelectedStyle : &GetStyle());
	}

	if (Action == TEXT("Evolve"))
	{
		if (UButtonSlot* Thumb = Cast<UButtonSlot>(GetContentSlot()))
		{
			Thumb->SetHorizontalAlignment(bSelected ? HAlign_Right : HAlign_Left);
		}
	}
	else if (UTextBlock* Caption = Cast<UTextBlock>(GetContent()))
	{
		if (Action == TEXT("Pause"))
		{
			Caption->SetText(bSelected ? LOCTEXT("Resume", "Resume") : LOCTEXT("Pause", "Pause"));
		}
		else if (Action == TEXT("Guide"))
		{
			Caption->SetText(bSelected ? LOCTEXT("GuideOn", "Guide on") : LOCTEXT("GuideOff", "Guide off"));
		}
	}
}

void UPoseActionButtonGPT63Astra::Dispatch()
{
	if (UPosePanelGPT63Astra* Panel = GetTypedOuter<UPosePanelGPT63Astra>())
	{
		Panel->RunAction(Action);
	}
}

void UPosePanelGPT63Astra::Connect(ACoastStage* Stage)
{
	Scene = Stage;
	Controls.Reset();
	WidgetTree->ForEachWidget([this](UWidget* Child)
	{
		if (UPoseActionButtonGPT63Astra* Control = Cast<UPoseActionButtonGPT63Astra>(Child))
		{
			Control->OnClicked.AddUniqueDynamic(Control, &UPoseActionButtonGPT63Astra::Dispatch);
			Controls.Add(Control);
		}
	});
	if (MoistureSlider)
	{
		MoistureSlider->OnValueChanged.AddUniqueDynamic(this, &ThisClass::ChangeMoisture);
	}
	Refresh();
}

void UPosePanelGPT63Astra::RunAction(FName Action)
{
	if (ACoastStage* Stage = Scene.Get())
	{
		Stage->Action(Action);
	}
}

FReply UPosePanelGPT63Astra::NativeOnPreviewKeyDown(const FGeometry& InGeometry, const FKeyEvent& InKeyEvent)
{
	// Keep the viewport shortcuts consistent when a button or the slider has focus.
	const FKey Key = InKeyEvent.GetKey();
	if (Scene.IsValid() && (Key == EKeys::SpaceBar || Key == EKeys::Home))
	{
		if (!InKeyEvent.IsRepeat())
		{
			RunAction(Key == EKeys::SpaceBar ? TEXT("Pause") : TEXT("Home"));
		}
		return FReply::Handled();
	}
	return Super::NativeOnPreviewKeyDown(InGeometry, InKeyEvent);
}

void UPosePanelGPT63Astra::Refresh()
{
	const ACoastStage* Stage = Scene.Get();
	if (!Stage)
	{
		return;
	}

	for (UPoseActionButtonGPT63Astra* Control : Controls)
	{
		Control->SetSelected(Stage->IsSelected(Control->Action));
		if (Control->Action == TEXT("Guide"))
		{
			const ESlateVisibility Target = Stage->IsSelected(TEXT("Full"))
				? ESlateVisibility::Visible : ESlateVisibility::Collapsed;
			if (Control->GetVisibility() != Target)
			{
				Control->SetVisibility(Target);
			}
		}
	}

	const bool bPaused = Stage->IsSelected(TEXT("Pause"));
	if (PlaybackState && (!LastPaused.IsSet() || LastPaused.GetValue() != bPaused))
	{
		PlaybackState->SetText(bPaused ? LOCTEXT("Paused", "\u2022  PAUSED") : LOCTEXT("Live", "\u2022  LIVE"));
		PlaybackState->SetColorAndOpacity(FSlateColor(FLinearColor::FromSRGBColor(
			bPaused ? FColor(158, 84, 48) : FColor(0, 116, 104))));
		LastPaused = bPaused;
	}
	DisplayMoisture(Stage->GetMoisture());
}

void UPosePanelGPT63Astra::ChangeMoisture(float Value)
{
	if (!bSynchronizing)
	{
		if (ACoastStage* Stage = Scene.Get())
		{
			Stage->SetMoisture(Value);
			DisplayMoisture(Stage->GetMoisture());
		}
	}
}

void UPosePanelGPT63Astra::DisplayMoisture(float Value)
{
	if (MoistureSlider && !FMath::IsNearlyEqual(MoistureSlider->GetValue(), Value))
	{
		// In UE 5.8, USlider::SetValue also broadcasts OnValueChanged.
		TGuardValue<bool> Guard(bSynchronizing, true);
		MoistureSlider->SetValue(Value);
	}
	if (MoistureFill && !FMath::IsNearlyEqual(MoistureFill->GetPercent(), Value))
	{
		MoistureFill->SetPercent(Value);
	}
	const int32 Percent = FMath::RoundToInt(100.0f * Value);
	if (MoistureAmount && Percent != LastPercent)
	{
		MoistureAmount->SetText(FText::FromString(FString::Printf(TEXT("%d%%"), Percent)));
		LastPercent = Percent;
	}
}

#undef LOCTEXT_NAMESPACE
