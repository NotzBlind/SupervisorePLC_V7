import { Component, EventEmitter, input, Output } from "@angular/core";

@Component({
	selector: "app-button",
	imports: [],
	templateUrl: "./button.html",
	styleUrls: ["./button.scss"],
})
export class Button {
	type = input<string>("text");
	label = input<string>();
	iconname = input<string>();
	variant = input<string>();
    disabled = input<boolean>();
	buttonClass = "button-container";

    @Output() onClick = new EventEmitter<any>()

	ngOnInit() {
		if (this.variant() === "transparent") {
			this.buttonClass += " transparent-bg";
		}
		if (this.type() === "text") {
			this.buttonClass += " text-only";
		}
	}

    click(){
        if(!this.disabled()){
            this.onClick.emit();
        }
    }
}
