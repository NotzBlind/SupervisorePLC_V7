import { Component } from "@angular/core";
import { Login } from "../login/login";

@Component({
	selector: "app-home",
	imports: [Login],
	templateUrl: "./home.html",
	styleUrls: ["./home.scss"],
})
export class Home {}
