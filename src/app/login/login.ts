import { Component, signal } from "@angular/core";
import { Card } from "../base-components/card/card";
import { Input } from "../base-components/input/input";
import { Button } from "../base-components/button/button";
import { MatProgressSpinnerModule } from "@angular/material/progress-spinner";
import { AccessService } from "../service/access-service/access.service";
import { delay } from "rxjs";

@Component({
	selector: "app-login",
	imports: [Card, Input, Button, MatProgressSpinnerModule],
    providers: [{provide: AccessService}],
	templateUrl: "./login.html",
	styleUrls: ["./login.scss"],
})
export class Login {
	username: string = "";
	password: string = "";
	isPasswordVisible = false;
	showLoginError = signal(false);
	isLoading = signal(false);

    constructor(private accessService:AccessService){}

	changeUsername(event: any) {
		this.username = event.detail.value;
		this.showLoginError.set(false);
	}

	changePassword(event: any) {
		this.password = event.detail.value;
		this.showLoginError.set(false);
	}

	togglePasswordVisibility() {
		this.isPasswordVisible = !this.isPasswordVisible;
	}

	attemptLogin() {
		console.log("attempting login");
		this.isLoading.set(true);
        let loginObservable = {
            next: () => {
                console.log("success")
                this.isLoading.set(false);
            },
            error: () => {
                console.log("error")
                this.isLoading.set(false);
                this.showLoginError.set(true);
            }
        };
        this.accessService.login(this.username, this.password).subscribe(loginObservable);
	}
}
