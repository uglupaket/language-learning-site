const dictionaryForm = document.querySelector("#dictionary-form");
const dictionaryResult = document.querySelector("#dictionary-result");

if (dictionaryForm && dictionaryResult) {
    dictionaryForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const word = document.querySelector("#word-input").value.trim();
        if (!word) return;

        dictionaryResult.textContent = "Ізделуде...";

        try {
            const response = await fetch(`/api/dictionary?word=${encodeURIComponent(word)}`);
            const data = await response.json();

            if (!response.ok || data.error) {
                dictionaryResult.textContent = data.error || "API қатесі.";
                return;
            }

            dictionaryResult.innerHTML = `
                <strong>${data.word}</strong>
                <span>${data.partOfSpeech || ""}</span>
                <p>${data.definition}</p>
                ${data.example ? `<small>Example: ${data.example}</small>` : ""}
                <small>Source: ${data.source}</small>
            `;
        } catch (error) {
            dictionaryResult.textContent = "Сервермен байланыс орнамады.";
        }
    });
}

document.querySelectorAll(".danger-button").forEach((button) => {
    button.addEventListener("click", (event) => {
        const confirmed = window.confirm("Бұл жазбаны өшіруді растайсыз ба?");
        if (!confirmed) {
            event.preventDefault();
        }
    });
});
