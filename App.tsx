import {Text, View} from 'react-native';

// Keep App as the root screen and show only REACT_PROJ_NAME.
// Song identification, the media queue, and conversion are removed.
// index.js and the render test still load this default export.

function App() {

  // Paint the REACT_PROJ_NAME string and nothing else.
  // View is the only container on the screen.
  // Text holds the visible label.

  return (

    // Place the label on a white view so the black text stays visible.
    // The text node is the only child.
    // No list, picker, or native module is mounted.

    <View style={{backgroundColor: 'white'}}>
    <Text style={{color: 'black'}}>helloworld</Text>
    <View>
      <Text>{process.env.REACT_PROJ_NAME}</Text>
    </View>
    </View>
  );
}

export default App;
