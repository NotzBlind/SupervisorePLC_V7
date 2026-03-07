import { HttpClient } from "@angular/common/http";
import { Injectable } from "@angular/core";
import { Router } from "@angular/router";
import { concatMap, delay, Observable, of } from "rxjs";

@Injectable({
	providedIn: "root",
})
export class AccessService {
	baseAuthURL: string = "/api/login";

	constructor(
		private httpClient: HttpClient,
	) {}

	login(username: string, password: string): Observable<any> {
		return this.httpClient.post<any>(`${this.baseAuthURL}`, {
			username: username,
			password: password,
		});
	}

	logout() {
		
	}
}
