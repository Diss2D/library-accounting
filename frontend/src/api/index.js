const API_URL = import.meta.env?.VITE_API_URL || "http://127.0.0.1:8000/api/v1";
let accessToken = null;
let unauthorizedHandler = null;

export function setAccessToken(token) {
    accessToken = token;
}
export function setUnauthorizedHandler(handler) {
    unauthorizedHandler = handler;
}

async function request(path, method = "GET", data, authenticated = true, responseType = "json") {
    const headers = {
        Accept: responseType === "blob" ? "*/*" : "application/json, application/problem+json",
    };
    const token = authenticated ? accessToken : null;

    if (token) {
        headers.Authorization = `Bearer ${token}`;
    }
    if (data !== undefined) {
        headers["Content-Type"] = "application/json";
    }

    let response;

    try {
        response = await fetch(`${API_URL}${path}`, {
            method,
            headers,
            body: data === undefined ? undefined : JSON.stringify(data),
        });
    } catch {
        throw new Error("Не удалось подключиться к серверу");
    }

    if (response.status === 204) {
        return;
    }

    if (response.ok && responseType === "blob") {
        return response.blob();
    }

    const result = await response.json().catch(() => null);

    if (!response.ok) {
        const message =
            typeof result?.detail === "string" ? result.detail : "Не удалось выполнить запрос";
        const field = result?.field;
        if (response.status === 401 && token && token === accessToken) {
            setAccessToken(null);
            unauthorizedHandler?.();
        }

        const error = new Error(message);
        error.field = field;
        throw error;
    }

    return result;
}

export async function login({ email, password }) {
    return request("/sessions", "POST", { email, password }, false);
}

export async function register({ full_name, email, password }) {
    return request("/users", "POST", { full_name, email, password }, false);
}

export async function getPublicationGenres() {
    return request("/publications/genres");
}

export async function getPublications({
    search = "",
    genre = "",
    sort = "title",
    direction = "asc",
    page = 1,
    pageSize = 5,
} = {}) {
    const params = new URLSearchParams({
        search,
        genre,
        sort,
        direction,
        page,
        page_size: pageSize,
    });
    return request(`/publications?${params}`);
}

export async function getPublication(id) {
    return request(`/publications/${id}`);
}

export async function createPublication(data) {
    return request("/publications", "POST", data);
}

export async function updatePublication(id, data) {
    return request(`/publications/${id}`, "PUT", data);
}

export async function deletePublication(id) {
    return request(`/publications/${id}`, "DELETE");
}

function listParams({ search = "", sort = "id", direction = "asc", page = 1, pageSize = 10 } = {}) {
    return new URLSearchParams({ search, sort, direction, page, page_size: pageSize });
}

export async function getCopies(publicationId, options = {}) {
    const params = listParams(options);
    if (options.available !== undefined && options.available !== "") {
        params.set("available", options.available);
    }
    return request(`/publications/${publicationId}/copies?${params}`);
}

export async function createCopy(publicationId, inventoryNumber) {
    return request("/copies", "POST", {
        publication_id: publicationId,
        inventory_number: inventoryNumber,
    });
}

export async function updateCopy(id, inventoryNumber) {
    return request(`/copies/${id}`, "PUT", { inventory_number: inventoryNumber });
}

export async function getReaders(options) {
    return request(`/readers?${listParams(options)}`);
}

// Для списков выбора в форме выдачи нужны все записи, а не только первая страница.
async function getAllPages(loadPage) {
    const items = [];
    const pageSize = 100;
    let page = 1;
    while (true) {
        const result = await loadPage({ page, pageSize });
        items.push(...result.items);
        if (items.length >= result.total || result.items.length < pageSize) {
            return items;
        }
        page++;
    }
}

export async function getAllReaders() {
    return getAllPages(getReaders);
}

export async function updateReader(id, data) {
    return request(`/readers/${id}`, "PUT", data);
}

function loanParams({
    search = "",
    status = "",
    sort = "loan_date",
    direction = "desc",
    page = 1,
    pageSize = 10,
} = {}) {
    return new URLSearchParams({ search, status, sort, direction, page, page_size: pageSize });
}

export async function getLoans(options) {
    return request(`/loans?${loanParams(options)}`);
}

export async function getAvailableCopies(options = {}) {
    const params = listParams(options);
    if (options.publicationId !== undefined) {
        params.set("publication_id", options.publicationId);
    }
    return request(`/copies/available?${params}`);
}

export async function getAllAvailableCopies() {
    return getAllPages(getAvailableCopies);
}

export async function createLoan(data) {
    return request("/loans", "POST", data);
}

export async function returnLoan(id, returnDate) {
    return request(`/loans/${id}`, "PATCH", { return_date: returnDate });
}

export async function getMyLoans(options) {
    return request(`/loans/mine?${loanParams(options)}`);
}

export function getTodayDate() {
    const today = new Date();

    const year = today.getFullYear();
    const month = String(today.getMonth() + 1).padStart(2, "0");
    const day = String(today.getDate()).padStart(2, "0");

    return `${year}-${month}-${day}`;
}

function statisticsParams({ date_from = "", date_to = "", genre = "" } = {}) {
    const params = new URLSearchParams();
    if (date_from) params.set("date_from", date_from);
    if (date_to) params.set("date_to", date_to);
    if (genre) params.set("genre", genre);
    return params;
}

export async function getStatistics(filters) {
    return request(`/statistics?${statisticsParams(filters)}`);
}

export async function getDebtorsReport(filters) {
    return request(`/reports/debtors?${statisticsParams(filters)}`, "GET", undefined, true, "blob");
}

export async function getLoansReport(filters) {
    return request(`/reports/loans?${statisticsParams(filters)}`, "GET", undefined, true, "blob");
}
