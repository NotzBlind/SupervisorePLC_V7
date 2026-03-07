import { Component, EventEmitter, input, Output } from "@angular/core";

@Component({
	selector: "app-input",
	imports: [],
	templateUrl: "./input.html",
	styleUrls: ["./input.scss"],
})
export class Input {
	type = input.required<string>();
	placeholder = input.required<string>();
    variant = input();
    disabled = input();
    fieldClass = "mat-input";

    @Output() onChange = new EventEmitter();

    ngOnInit(){
        if(this.variant() === "icon-right"){
            this.fieldClass += " pad-right";
        }
    }

    sendData(event:any){
        this.onChange.emit({detail: {value: event.target.value}});
    }
}
