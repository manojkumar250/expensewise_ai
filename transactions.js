const typeSelect = document.querySelector("#type");
const categorySelect = document.querySelector("#category");

function filterCategories() {
    const selectedType = typeSelect.value;
    const options = Array.from(categorySelect.options);
    let selectedOptionIsValid = false;

    options.forEach((option) => {
        const isValid = option.dataset.type === selectedType;
        option.hidden = !isValid;
        option.disabled = !isValid;
        if (option.selected && isValid) {
            selectedOptionIsValid = true;
        }
    });

    if (!selectedOptionIsValid) {
        const firstValidOption = options.find((option) => option.dataset.type === selectedType);
        if (firstValidOption) {
            firstValidOption.selected = true;
        }
    }
}

if (typeSelect && categorySelect) {
    typeSelect.addEventListener("change", filterCategories);
    filterCategories();
}
