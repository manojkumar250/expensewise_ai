const questionInput = document.querySelector("#question");
document.querySelectorAll(".suggested-question").forEach((button) => {
    button.addEventListener("click", () => {
        questionInput.value = button.dataset.question;
        questionInput.focus();
    });
});
